import uuid
from datetime import datetime

from flask import Blueprint, jsonify, request

from models import Column, ColumnStatistic, Dataset, DataQualityResult, Job, LineageEdge, Run, db

api_bp = Blueprint("api", __name__)


# ---------------------------------------------------------------------------
# 1. Register / upsert a dataset
# ---------------------------------------------------------------------------
@api_bp.route("/datasets", methods=["POST"])
def register_dataset():
    data = request.get_json(silent=True)
    if not data or "uri" not in data or "name" not in data:
        return jsonify({"error": "name and uri are required"}), 400

    dataset = Dataset.query.filter_by(uri=data["uri"]).first()
    status_code = 200
    if not dataset:
        dataset = Dataset(name=data["name"], uri=data["uri"], description=data.get("description"))
        db.session.add(dataset)
        db.session.flush()
        status_code = 201
    else:
        dataset.name = data["name"]
        dataset.description = data.get("description", dataset.description)
        dataset.updated_at = datetime.utcnow()

    run_id = data.get("run_id")

    for col in data.get("schema", []):
        existing_col = Column.query.filter_by(dataset_id=dataset.id, name=col["name"]).first()
        if not existing_col:
            existing_col = Column(
                dataset_id=dataset.id,
                name=col["name"],
                data_type=col.get("data_type"),
                is_nullable=col.get("is_nullable", True),
            )
            db.session.add(existing_col)
            db.session.flush()
        else:
            existing_col.data_type = col.get("data_type", existing_col.data_type)
            existing_col.is_nullable = col.get("is_nullable", existing_col.is_nullable)

        stats = col.get("stats")
        if stats:
            db.session.add(
                ColumnStatistic(
                    column_id=existing_col.id,
                    run_id=run_id,
                    null_fraction=stats.get("null_fraction"),
                    distinct_count=stats.get("distinct_count"),
                    min_value=str(stats.get("min_value")) if stats.get("min_value") is not None else None,
                    max_value=str(stats.get("max_value")) if stats.get("max_value") is not None else None,
                )
            )

    db.session.commit()
    return jsonify({"id": str(dataset.id), "name": dataset.name, "uri": dataset.uri}), status_code


# ---------------------------------------------------------------------------
# 2. Retrieve full dataset profile
# ---------------------------------------------------------------------------
@api_bp.route("/datasets/<dataset_id>", methods=["GET"])
def get_dataset(dataset_id):
    dataset = Dataset.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "not found"}), 404

    schema = [
        {"name": c.name, "data_type": c.data_type, "is_nullable": c.is_nullable}
        for c in dataset.columns
    ]

    latest_dq = (
        DataQualityResult.query.filter_by(dataset_id=dataset.id)
        .order_by(DataQualityResult.id.desc())
        .limit(50)
        .all()
    )

    return (
        jsonify(
            {
                "id": str(dataset.id),
                "name": dataset.name,
                "uri": dataset.uri,
                "description": dataset.description,
                "schema": schema,
                "latest_dq": [
                    {
                        "rule_name": r.rule_name,
                        "is_successful": r.is_successful,
                        "observed_value": r.observed_value,
                        "expected_value": r.expected_value,
                        "error_message": r.error_message,
                    }
                    for r in latest_dq
                ],
            }
        ),
        200,
    )


# ---------------------------------------------------------------------------
# 3. Search datasets by name
# ---------------------------------------------------------------------------
@api_bp.route("/datasets/search", methods=["GET"])
def search_datasets():
    q = request.args.get("q", "")
    results = Dataset.query.filter(Dataset.name.ilike(f"%{q}%")).all()
    return jsonify([{"id": str(d.id), "name": d.name, "uri": d.uri} for d in results]), 200


# ---------------------------------------------------------------------------
# 4. Ingest data quality results for a run
# ---------------------------------------------------------------------------
@api_bp.route("/runs/<run_id>/dq", methods=["POST"])
def ingest_dq(run_id):
    data = request.get_json(silent=True) or {}
    dataset_id = data.get("dataset_id")
    results = data.get("results", [])

    if not dataset_id or not results:
        return jsonify({"error": "dataset_id and results are required"}), 400

    for r in results:
        db.session.add(
            DataQualityResult(
                run_id=run_id,
                dataset_id=dataset_id,
                rule_name=r["rule_name"],
                is_successful=r["is_successful"],
                observed_value=str(r.get("observed_value")),
                expected_value=str(r.get("expected_value")),
                error_message=r.get("error_message"),
            )
        )
    db.session.commit()
    return jsonify({"stored": len(results)}), 201


# ---------------------------------------------------------------------------
# 5. OpenLineage event ingestion
# ---------------------------------------------------------------------------
def _get_or_create_dataset(namespace, name):
    uri = f"{namespace}/{name}"
    ds = Dataset.query.filter_by(uri=uri).first()
    if not ds:
        ds = Dataset(name=name, uri=uri)
        db.session.add(ds)
        db.session.flush()
    return ds


@api_bp.route("/lineage/events", methods=["POST"])
def ingest_lineage_event():
    event = request.get_json(force=True, silent=True) or {}

    job_data = event.get("job", {}) or {}
    run_data = event.get("run", {}) or {}
    event_type = event.get("eventType", "START")
    run_id = run_data.get("runId") or str(uuid.uuid4())

    job = Job.query.filter_by(
        namespace=job_data.get("namespace", "default"), name=job_data.get("name", "unknown")
    ).first()
    if not job:
        job = Job(namespace=job_data.get("namespace", "default"), name=job_data.get("name", "unknown"))
        db.session.add(job)
        db.session.flush()

    run = Run.query.get(run_id)
    if not run:
        run = Run(id=run_id, job_id=job.id, run_state=event_type, started_at=datetime.utcnow())
        db.session.add(run)
    else:
        run.run_state = event_type
        if event_type in ("COMPLETE", "FAIL"):
            run.ended_at = datetime.utcnow()

    input_ds = [_get_or_create_dataset(i.get("namespace", "default"), i["name"]) for i in event.get("inputs", [])]
    output_ds = [_get_or_create_dataset(o.get("namespace", "default"), o["name"]) for o in event.get("outputs", [])]

    if event_type == "COMPLETE":
        for src in input_ds:
            for tgt in output_ds:
                db.session.add(
                    LineageEdge(source_dataset_id=src.id, target_dataset_id=tgt.id, run_id=run.id)
                )

    db.session.commit()
    return jsonify({"run_id": str(run.id), "status": "recorded"}), 201


# ---------------------------------------------------------------------------
# 6. Lineage retrieval
# ---------------------------------------------------------------------------
@api_bp.route("/datasets/<dataset_id>/lineage", methods=["GET"])
def get_lineage(dataset_id):
    upstream = (
        db.session.query(Dataset)
        .join(LineageEdge, LineageEdge.source_dataset_id == Dataset.id)
        .filter(LineageEdge.target_dataset_id == dataset_id)
        .all()
    )
    downstream = (
        db.session.query(Dataset)
        .join(LineageEdge, LineageEdge.target_dataset_id == Dataset.id)
        .filter(LineageEdge.source_dataset_id == dataset_id)
        .all()
    )

    return (
        jsonify(
            {
                "upstream": [{"id": str(d.id), "name": d.name} for d in upstream],
                "downstream": [{"id": str(d.id), "name": d.name} for d in downstream],
            }
        ),
        200,
    )


@api_bp.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200