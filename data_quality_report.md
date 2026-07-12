# Data Quality Report

This document describes the data quality rules executed by `pipeline/run_pipeline.py`
against the `openfoodfacts_products` dataset on every run, and why each rule matters.

| Rule name | Type | Description | Why it matters |
|---|---|---|---|
| `code_not_null` | Completeness | Every row must have a non-null `code` (the product's unique barcode identifier). | `code` is the primary business key for a product; a null code means the record can't be reliably identified or deduplicated downstream. |
| `code_unique` | Uniqueness | No two rows may share the same `code`. | Duplicate barcodes indicate ingestion errors (e.g. a source file re-scraped or double-loaded) and would corrupt any downstream join keyed on `code`. |
| `product_name_fill_rate_above_50pct` | Completeness (threshold) | At least 50% of rows must have a non-null `product_name`. | A catalog where most products lack a human-readable name is not usable for search/discovery use cases; this is a "soft" completeness threshold rather than a hard 100% requirement because some source records are legitimately incomplete. |
| `energy_100g_within_range` | Range / plausibility | `energy_100g` values must fall between 0 and 4000 (kJ per 100g), the physically plausible range for food energy density. | Catches sensor/unit errors and unit-conversion bugs (e.g. kcal accidentally loaded as kJ) that would otherwise silently skew nutritional analytics. |
| `row_count_at_least_1000` | Volume | The dataset must contain at least 1,000 rows. | Guards against a truncated or partially-failed extract being mistaken for a complete load. |
| `salt_100g_within_range` | Range / plausibility | `salt_100g` values must fall between 0 and 100 (grams per 100g, i.e. a valid percentage). | Salt content can't physically exceed the total mass of the product; values outside this range indicate a parsing or unit error. |
| `nutriscore_grade_in_allowed_set` | Categorical validity | Every non-null `nutriscore_grade` value must be one of `{a, b, c, d, e}`. | The Nutri-Score is a controlled vocabulary; any other value indicates upstream data corruption or a schema change that consumers need to know about. |

## How results are produced

Each rule is evaluated in `run_dq_checks()` in `pipeline/run_pipeline.py` against the
in-memory pandas DataFrame for the current run. Every rule produces a structured result
(`rule_name`, `is_successful`, `observed_value`, `expected_value`) — the same shape you'd
get back from a Great Expectations `ExpectationSuite` validation result — and the full set
is POSTed to `POST /api/v1/runs/{run_id}/dq` immediately after profiling, before the
pipeline emits its OpenLineage `COMPLETE` event.

## Swapping in Great Expectations or Soda Core

The hand-rolled checks here are intentionally structured to be a drop-in replacement for
a real Great Expectations `Checkpoint` result or a Soda Core `scan.get_scan_results()`
payload — only `run_dq_checks()` needs to change; the rest of the pipeline (registration,
posting results, emitting lineage events) is unaffected.