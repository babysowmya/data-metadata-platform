"""
Reads the product catalog CSV, profiles it, runs data quality checks,
and reports everything to the metadata catalog API while emitting
OpenLineage START / COMPLETE / FAIL events.
"""
import uuid
from datetime import datetime, timezone

import pandas as pd
import requests

API_URL = "http://api:5000/api/v1"
CSV_PATH = "data/products.csv"


# ---------------------------------------------------------------------------
# Profiling
# ---------------------------------------------------------------------------
def infer_schema_and_stats(df: pd.DataFrame):
    schema = []
    for col in df.columns:
        series = df[col]
        is_numeric = pd.api.types.is_numeric_dtype(series)
        schema.append(
            {
                "name": col,
                "data_type": str(series.dtype),
                "is_nullable": bool(series.isnull().any()),
                "stats": {
                    "null_fraction": float(series.isnull().mean()),
                    "distinct_count": int(series.nunique()),
                    "min_value": float(series.min()) if is_numeric and series.notnull().any() else None,
                    "max_value": float(series.max()) if is_numeric and series.notnull().any() else None,
                },
            }
        )
    return schema


def register_dataset(df: pd.DataFrame, run_id: str) -> str:
    payload = {
        "name": "openfoodfacts_products",
        "uri": "file/openfoodfacts_products",
        "description": "OpenFoodFacts-style product catalog (profiled + validated by pipeline)",
        "run_id": run_id,
        "schema": infer_schema_and_stats(df),
    }
    resp = requests.post(f"{API_URL}/datasets", json=payload, timeout=30)
    resp.raise_for_status()
    return resp.json()["id"]


# ---------------------------------------------------------------------------
# Data quality checks (>= 5 rules, hand-rolled but structured like a
# Great Expectations validation result: rule name, success, observed/expected)
# ---------------------------------------------------------------------------
def run_dq_checks(df: pd.DataFrame):
    results = []

    def check(rule_name, condition, observed, expected):
        results.append(
            {
                "rule_name": rule_name,
                "is_successful": bool(condition),
                "observed_value": observed,
                "expected_value": expected,
            }
        )

    null_count = int(df["code"].isnull().sum())
    check("code_not_null", null_count == 0, null_count, 0)

    dup_count = int(df["code"].duplicated().sum())
    check("code_unique", dup_count == 0, dup_count, 0)

    name_fill_rate = float(df["product_name"].notnull().mean())
    check("product_name_fill_rate_above_50pct", name_fill_rate > 0.5, round(name_fill_rate, 3), ">0.5")

    energy_in_range = bool(df["energy_100g"].dropna().between(0, 4000).all())
    check("energy_100g_within_range", energy_in_range, float(df["energy_100g"].max()), "0-4000")

    row_count = len(df)
    check("row_count_at_least_1000", row_count >= 1000, row_count, ">=1000")

    salt_in_range = bool(df["salt_100g"].dropna().between(0, 100).all())
    check("salt_100g_within_range", salt_in_range, float(df["salt_100g"].max()), "0-100")

    grade_values = set(df["nutriscore_grade"].dropna().unique())
    valid_grades = {"a", "b", "c", "d", "e"}
    check(
        "nutriscore_grade_in_allowed_set",
        grade_values.issubset(valid_grades),
        sorted(grade_values),
        sorted(valid_grades),
    )

    return results


def post_dq_results(run_id: str, dataset_id: str, results: list):
    resp = requests.post(
        f"{API_URL}/runs/{run_id}/dq",
        json={"dataset_id": dataset_id, "results": results},
        timeout=30,
    )
    resp.raise_for_status()


# ---------------------------------------------------------------------------
# OpenLineage events
# ---------------------------------------------------------------------------
def emit_ol_event(run_id: str, event_type: str, inputs=None, outputs=None):
    payload = {
        "eventType": event_type,
        "eventTime": datetime.now(timezone.utc).isoformat(),
        "run": {"runId": run_id},
        "job": {"namespace": "pipeline", "name": "profile_and_validate_products"},
        "inputs": inputs or [],
        "outputs": outputs or [],
    }
    resp = requests.post(f"{API_URL}/lineage/events", json=payload, timeout=30)
    resp.raise_for_status()
    return payload


def main():
    run_id = str(uuid.uuid4())
    emit_ol_event(run_id, "START")
    print(f"[{run_id}] START event emitted.")

    try:
        df = pd.read_csv(CSV_PATH, sep="\t", low_memory=False)
        print(f"[{run_id}] Loaded {len(df)} rows, {len(df.columns)} columns.")

        dataset_id = register_dataset(df, run_id)
        print(f"[{run_id}] Dataset registered: {dataset_id}")

        dq_results = run_dq_checks(df)
        post_dq_results(run_id, dataset_id, dq_results)
        print(f"[{run_id}] {len(dq_results)} DQ results posted.")

        emit_ol_event(
            run_id,
            "COMPLETE",
            inputs=[{"namespace": "file", "name": "products_raw_csv"}],
            outputs=[{"namespace": "file", "name": "openfoodfacts_products"}],
        )
        print(f"[{run_id}] COMPLETE event emitted. Pipeline run finished successfully.")

    except Exception as e:
        emit_ol_event(run_id, "FAIL")
        print(f"[{run_id}] Pipeline FAILED: {e}")
        raise


if __name__ == "__main__":
    main()