"""Internal write path for a trusted caller. Never infer a user from an HTTP upload."""
from hashlib import sha256
from uuid import UUID

from sqlalchemy import func

from app.db.models import (
    AuditEvent, DatasetVersion, ExportArtifact, MappingApproval, MappingVersion, ProcessingRun, ValidationSummary,
)
from app.db.repository import MetadataRepository
from app.schemas import DatasetProfile
from app.services.workflow import CompletedRun


def register_version(
    repo: MetadataRepository, *, owner_id: UUID, dataset_id: UUID, version: int,
    profile: DatasetProfile, content: bytes,
) -> DatasetVersion:
    """Reuse the upload UUID so two equally sized sources cannot be interchanged."""
    repo.dataset(owner_id, dataset_id)
    return repo.insert(DatasetVersion(
        id=UUID(profile.upload_id), dataset_id=dataset_id, owner_id=owner_id, version=version,
        source_sha256=sha256(content).hexdigest(), byte_count=len(content),
        row_count=profile.row_count, column_count=profile.column_count,
    ))


def record_approved_run(
    repo: MetadataRepository, *, owner_id: UUID, version_id: UUID, mapping_number: int,
    completed: CompletedRun,
    artifacts: dict[str, tuple[UUID, int]],
) -> ProcessingRun:
    """Record the metadata of a completed local run in one caller-owned transaction."""
    source = repo.version(owner_id, version_id)
    dataset = repo.dataset(owner_id, source.dataset_id)
    plan, result = completed.plan, completed.response
    if UUID(plan.upload_id) != source.id or result.total_rows != source.row_count:
        raise ValueError("Source and processing metadata disagree.")
    mapping = repo.insert(MappingVersion(
        dataset_version_id=version_id, owner_id=owner_id, version=mapping_number,
        schema_version="product_inventory/v1",
        selections=[item.model_dump(exclude_none=True, exclude={"approved"}) for item in plan.mappings],
    ))
    approval = repo.insert(MappingApproval(mapping_version_id=mapping.id, approved_by=owner_id))
    repo.insert(AuditEvent(dataset_id=dataset.id, actor_id=owner_id, action="mapping.approved"))
    run = repo.insert(ProcessingRun(
        id=UUID(result.process_id), approval_id=approval.id, rules_version="phase-a/v1", status="completed", finished_at=func.now(),
    ))
    repo.insert(ValidationSummary(
        run_id=run.id, total_rows=result.total_rows, accepted_rows=result.accepted_rows,
        quarantined_rows=result.quarantined_rows, quarantine_count=result.quarantine_count,
        quality_score=result.quality_score,
    ))
    for kind, (key, size) in artifacts.items():
        repo.insert(ExportArtifact(
            run_id=run.id, kind=kind, storage_key=key, byte_count=size, expires_at=dataset.expires_at,
        ))
    repo.insert(AuditEvent(dataset_id=dataset.id, actor_id=owner_id, action="run.completed"))
    return run
