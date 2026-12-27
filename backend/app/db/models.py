"""PostgreSQL metadata only. Source rows and generated files live outside this schema."""
from datetime import datetime
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = sa.MetaData(naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    })
    type_annotation_map = {datetime: sa.DateTime(timezone=True)}


class Record:
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    created_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class User(Record, Base):
    __tablename__ = "users"
    subject: Mapped[str] = mapped_column(sa.String(255), unique=True)
    __table_args__ = (sa.CheckConstraint("btrim(subject) <> ''", name="subject_present"),)


class Dataset(Record, Base):
    __tablename__ = "datasets"
    owner_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id", ondelete="RESTRICT"))
    label: Mapped[str] = mapped_column(sa.String(255))
    expires_at: Mapped[datetime] = mapped_column(index=True)
    __table_args__ = (
        sa.UniqueConstraint("id", "owner_id"),
        sa.Index(None, "owner_id", "created_at"),
        sa.CheckConstraint("btrim(label) <> ''", name="label_present"),
        sa.CheckConstraint("expires_at > created_at", name="retention"),
    )


class DatasetVersion(Record, Base):
    __tablename__ = "dataset_versions"
    dataset_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    version: Mapped[int]
    source_sha256: Mapped[str] = mapped_column(sa.String(64))
    byte_count: Mapped[int] = mapped_column(sa.BigInteger)
    row_count: Mapped[int]
    column_count: Mapped[int]
    __table_args__ = (
        sa.ForeignKeyConstraint(["dataset_id", "owner_id"], ["datasets.id", "datasets.owner_id"],
                                ondelete="CASCADE"),
        sa.UniqueConstraint("id", "owner_id"),
        sa.UniqueConstraint("dataset_id", "version"),
        sa.CheckConstraint("version > 0", name="version"),
        sa.CheckConstraint("source_sha256 ~ '^[0-9a-f]{64}$'", name="digest"),
        sa.CheckConstraint("row_count > 0 AND column_count > 0 AND byte_count > 0", name="size"),
    )


class MappingVersion(Record, Base):
    __tablename__ = "mapping_versions"
    dataset_version_id: Mapped[UUID]
    owner_id: Mapped[UUID]
    version: Mapped[int]
    schema_version: Mapped[str] = mapped_column(sa.String(64))
    selections: Mapped[list[dict]] = mapped_column(JSONB)
    __table_args__ = (
        sa.ForeignKeyConstraint(["dataset_version_id", "owner_id"],
                                ["dataset_versions.id", "dataset_versions.owner_id"], ondelete="CASCADE"),
        sa.UniqueConstraint("id", "owner_id"),
        sa.UniqueConstraint("dataset_version_id", "version"),
        sa.CheckConstraint("version > 0 AND btrim(schema_version) <> ''", name="version"),
        sa.CheckConstraint("jsonb_typeof(selections) = 'array' AND jsonb_array_length(selections) BETWEEN 1 AND 5 "
                           "AND octet_length(selections::text) <= 32768", name="bounded_selections"),
    )


class MappingApproval(Record, Base):
    __tablename__ = "mapping_approvals"
    mapping_version_id: Mapped[UUID] = mapped_column(unique=True)
    approved_by: Mapped[UUID]
    __table_args__ = (
        sa.ForeignKeyConstraint(["mapping_version_id", "approved_by"],
                                ["mapping_versions.id", "mapping_versions.owner_id"], ondelete="CASCADE"),
    )


class ProcessingRun(Record, Base):
    __tablename__ = "processing_runs"
    approval_id: Mapped[UUID] = mapped_column(sa.ForeignKey("mapping_approvals.id", ondelete="CASCADE"))
    rules_version: Mapped[str] = mapped_column(sa.String(64))
    status: Mapped[str] = mapped_column(sa.String(16))
    finished_at: Mapped[datetime | None]
    __table_args__ = (
        sa.Index(None, "approval_id", "created_at"),
        sa.CheckConstraint("btrim(rules_version) <> ''", name="rules_present"),
        sa.CheckConstraint("(status = 'running' AND finished_at IS NULL) OR "
                           "(status IN ('completed', 'failed') AND finished_at IS NOT NULL "
                           "AND finished_at >= created_at)", name="lifecycle"),
    )


class ValidationSummary(Record, Base):
    __tablename__ = "validation_summaries"
    run_id: Mapped[UUID] = mapped_column(sa.ForeignKey("processing_runs.id", ondelete="CASCADE"), unique=True)
    total_rows: Mapped[int]
    accepted_rows: Mapped[int]
    quarantined_rows: Mapped[int]
    quarantine_count: Mapped[int]
    quality_score: Mapped[int]
    __table_args__ = (
        sa.CheckConstraint("total_rows > 0 AND accepted_rows >= 0 AND quarantined_rows >= 0 "
                           "AND total_rows = accepted_rows + quarantined_rows", name="accounting"),
        sa.CheckConstraint("quarantine_count >= quarantined_rows AND "
                           "(quarantined_rows > 0 OR quarantine_count = 0)", name="rejections"),
        sa.CheckConstraint("quality_score BETWEEN 0 AND 100", name="quality"),
    )


class ExportArtifact(Record, Base):
    __tablename__ = "export_artifacts"
    run_id: Mapped[UUID] = mapped_column(sa.ForeignKey("processing_runs.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(sa.String(32))
    storage_key: Mapped[UUID] = mapped_column(unique=True)
    byte_count: Mapped[int] = mapped_column(sa.BigInteger)
    expires_at: Mapped[datetime] = mapped_column(index=True)
    __table_args__ = (
        sa.UniqueConstraint("run_id", "kind"),
        sa.CheckConstraint("kind IN ('cleaned.csv', 'validation.json', 'quarantine.csv', 'quarantine.json')",
                           name="kind"),
        sa.CheckConstraint("byte_count > 0 AND expires_at > created_at", name="size_retention"),
    )


class AuditEvent(Record, Base):
    __tablename__ = "audit_events"
    dataset_id: Mapped[UUID]
    actor_id: Mapped[UUID]
    action: Mapped[str] = mapped_column(sa.String(64))
    __table_args__ = (
        sa.ForeignKeyConstraint(["dataset_id", "actor_id"], ["datasets.id", "datasets.owner_id"],
                                ondelete="CASCADE"),
        sa.Index(None, "dataset_id", "created_at"),
        sa.CheckConstraint("action ~ '^[a-z][a-z0-9_.]{0,63}$'", name="action"),
    )
