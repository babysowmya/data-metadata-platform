import uuid
from datetime import datetime

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.dialects.postgresql import UUID

db = SQLAlchemy()


class Dataset(db.Model):
    __tablename__ = "datasets"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = db.Column(db.String(255), nullable=False)
    uri = db.Column(db.String(500), unique=True, nullable=False)
    description = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    columns = db.relationship("Column", backref="dataset", cascade="all, delete-orphan")


class Column(db.Model):
    __tablename__ = "columns"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dataset_id = db.Column(UUID(as_uuid=True), db.ForeignKey("datasets.id"), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    data_type = db.Column(db.String(50))
    is_nullable = db.Column(db.Boolean, default=True)

    stats = db.relationship("ColumnStatistic", backref="column", cascade="all, delete-orphan")


class Job(db.Model):
    __tablename__ = "jobs"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    namespace = db.Column(db.String(255), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text)


class Run(db.Model):
    __tablename__ = "runs"
    id = db.Column(UUID(as_uuid=True), primary_key=True)
    job_id = db.Column(UUID(as_uuid=True), db.ForeignKey("jobs.id"))
    run_state = db.Column(db.String(20), default="START")
    started_at = db.Column(db.DateTime)
    ended_at = db.Column(db.DateTime)


class ColumnStatistic(db.Model):
    __tablename__ = "column_statistics"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    column_id = db.Column(UUID(as_uuid=True), db.ForeignKey("columns.id"), nullable=False)
    run_id = db.Column(UUID(as_uuid=True), db.ForeignKey("runs.id"))
    null_fraction = db.Column(db.Float)
    distinct_count = db.Column(db.Integer)
    min_value = db.Column(db.Text)
    max_value = db.Column(db.Text)
    calculated_at = db.Column(db.DateTime, default=datetime.utcnow)


class DataQualityResult(db.Model):
    __tablename__ = "data_quality_results"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    run_id = db.Column(UUID(as_uuid=True), db.ForeignKey("runs.id"))
    dataset_id = db.Column(UUID(as_uuid=True), db.ForeignKey("datasets.id"))
    rule_name = db.Column(db.String(255), nullable=False)
    is_successful = db.Column(db.Boolean, nullable=False)
    observed_value = db.Column(db.Text)
    expected_value = db.Column(db.Text)
    error_message = db.Column(db.Text)


class LineageEdge(db.Model):
    __tablename__ = "lineage_edges"
    id = db.Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_dataset_id = db.Column(UUID(as_uuid=True), db.ForeignKey("datasets.id"), nullable=False)
    target_dataset_id = db.Column(UUID(as_uuid=True), db.ForeignKey("datasets.id"), nullable=False)
    run_id = db.Column(UUID(as_uuid=True), db.ForeignKey("runs.id"))
    edge_type = db.Column(db.String(50), default="INPUT_TO_OUTPUT")
    created_at = db.Column(db.DateTime, default=datetime.utcnow)