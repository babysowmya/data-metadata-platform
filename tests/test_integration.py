"""
End-to-end verification of the running platform.
Run this AFTER `docker compose up --build` has completed the pipeline run.

    python tests/test_integration.py

Exits 0 on success, 1 on failure.
"""
import sys

import requests

BASE = "http://localhost:5000/api/v1"


def main():
    print("1. Searching for dataset...")
    r = requests.get(f"{BASE}/datasets/search", params={"q": "openfoodfacts"}, timeout=10)
    r.raise_for_status()
    datasets = r.json()
    assert len(datasets) > 0, "Dataset not found via search endpoint"
    dataset_id = datasets[0]["id"]
    print(f"   Found dataset {dataset_id}")

    print("2. Fetching dataset profile...")
    r = requests.get(f"{BASE}/datasets/{dataset_id}", timeout=10)
    r.raise_for_status()
    profile = r.json()
    assert len(profile["schema"]) >= 15, f"Expected >=15 columns, got {len(profile['schema'])}"
    assert len(profile["latest_dq"]) >= 5, f"Expected >=5 DQ results, got {len(profile['latest_dq'])}"
    print(f"   {len(profile['schema'])} columns, {len(profile['latest_dq'])} DQ results")

    print("3. Fetching lineage graph...")
    r = requests.get(f"{BASE}/datasets/{dataset_id}/lineage", timeout=10)
    r.raise_for_status()
    lineage = r.json()
    assert len(lineage["upstream"]) > 0, "Expected at least one upstream lineage edge"
    print(f"   Upstream: {[d['name'] for d in lineage['upstream']]}")
    print(f"   Downstream: {[d['name'] for d in lineage['downstream']]}")

    print("\nAll integration checks passed.")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print(f"\nFAILED: {e}")
        sys.exit(1)
    except requests.RequestException as e:
        print(f"\nFAILED (request error): {e}")
        sys.exit(1)
    sys.exit(0)