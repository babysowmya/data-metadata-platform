# Data Metadata Platform

A centralized data catalog, quality-monitoring, and lineage-tracking platform built with
Flask, PostgreSQL, and the OpenLineage standard.

## Architecture

```
data-metadata-platform/
├── api/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── app.py
│   ├── models.py          // SQLAlchemy models
│   ├── routes.py          // API endpoints
│   └── config.py          // Configuration management
├── pipeline/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── run_pipeline.py    // Data processing and API interaction
├── db/
│   └── init.sql           // Initial database schema setup
├── examples/
│   └── openlineage_events/ // Sample JSON payloads
├── tests/
│   └── test_integration.py // Automated API validation script
├── data_quality_report.md // Documentation of implemented rules
├── docker-compose.yml     // Orchestrates API, DB, and Pipeline environments
└── README.md
```

### Why this schema

- `datasets` / `columns` model the catalog itself — what data exists and its shape.
- `column_statistics` is a point-in-time table (one row per column per run) so profiling
  history is preserved across runs rather than overwritten.
- `jobs` / `runs` model OpenLineage's Job/Run split: a `job` is the logical pipeline
  ("profile_and_validate_products"), a `run` is one execution of it.
- `data_quality_results` ties every rule outcome to the specific `run` and `dataset` it
  was evaluated against.
- `lineage_edges` is a plain adjacency list (`source_dataset_id -> target_dataset_id`,
  scoped to the `run_id` that created the edge) — the simplest relational representation
  of a lineage DAG, and trivially queryable for one-hop upstream/downstream lookups.

## Running it

```bash
docker compose up --build
```

This starts, in order:
1. `db` — Postgres 15, schema loaded automatically from `db/init.sql` on first boot.
2. `api` — Flask REST API on `localhost:5000`, waits for `db` to report healthy.
3. `pipeline` — runs once, waits for `api` to report healthy, then:
   - loads `pipeline/data/products.csv` (17-column, 5,000-row OpenFoodFacts-style catalog),
   - profiles every column and registers the dataset via `POST /datasets`,
   - runs 7 data quality rules and posts results via `POST /runs/<id>/dq`,
   - emits OpenLineage `START` and `COMPLETE` events via `POST /lineage/events`.

Watch the pipeline container's logs to confirm it finished:
```bash
docker compose logs pipeline
```
You should see a line ending in `Pipeline run finished successfully.`

## Verifying it worked

```bash
python tests/test_integration.py
```
Exits `0` and prints `All integration checks passed.` if the dataset, its schema, its
DQ results, and its lineage edges are all queryable through the API.

## Re-running the pipeline

Because dataset registration is idempotent on `uri` and every pipeline run gets a fresh
`run_id`, you can safely re-run the pipeline any number of times:
```bash
docker compose run --rm pipeline
```

## Manually exploring the API

```bash
# Search for a dataset
curl "http://localhost:5000/api/v1/datasets/search?q=openfoodfacts"

# Get the full profile (schema + latest DQ results)
curl "http://localhost:5000/api/v1/datasets/<dataset_id>"

# Get lineage
curl "http://localhost:5000/api/v1/datasets/<dataset_id>/lineage"
```

## Design decisions

- **Data quality checks are hand-rolled, not Great Expectations.** They're structured
  identically to a GE validation result (rule name, boolean success, observed/expected
  values) so they can be swapped for a real `ExpectationSuite`/`Checkpoint` without
  touching the API contract — see `data_quality_report.md` for the rationale and the
  swap-in instructions.
- **Idempotency** on `POST /datasets` is by `uri`, per the brief's FAQ — re-registering
  updates the dataset's columns/description rather than duplicating the row, while every
  pipeline execution still gets its own `run` row so history isn't lost.
- **The sample dataset** is a synthetic, OpenFoodFacts-shaped CSV (17 nutrition/metadata
  columns, 5,000 rows, realistic null rates and a handful of intentional duplicate
  barcodes) generated locally via `pipeline/generate_sample_data.py`, since the live
  OpenFoodFacts export wasn't reachable from the build environment. Swap
  `pipeline/data/products.csv` for the real export at any time — the pipeline makes no
  assumptions beyond the column names.

## Project structure

```
api/            Flask REST API (SQLAlchemy models, routes, Dockerfile)
pipeline/       Profiling + DQ + OpenLineage pipeline (Dockerfile, sample data generator)
db/             init.sql — schema, auto-loaded by Postgres on first boot
examples/       Sample OpenLineage START/COMPLETE payloads
tests/          test_integration.py — end-to-end HTTP verification script
data_quality_report.md   Documented DQ rules and rationale
docker-compose.yml        Orchestrates db + api + pipeline
```
## Author 
Sunkara Sowmya