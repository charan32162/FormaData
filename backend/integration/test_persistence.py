from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError, NoResultFound

from app.db import session as db
from app.db.models import (
    AuditEvent, Dataset, DatasetVersion, ExportArtifact, MappingApproval, MappingVersion,
    ProcessingRun, User, ValidationSummary,
)
from app.db.repository import MetadataRepository
from app.db.session import transaction
from app.main import app
from app.schemas import ProcessRequest
from app.services.csv_service import parse_csv
from app.services.metadata import record_approved_run, register_version
from app.services.workflow import InvalidPlan, process_dataset
from app.store import store


def expiry():
    return datetime.now(timezone.utc) + timedelta(days=1)


@pytest.fixture
def source(engine):
    data = b"Product,Stock\nDesk,9007199254740993\nChair,-1\n"
    profile = parse_csv(data, "sample.csv", 100, 10)
    plan = ProcessRequest(upload_id=profile.upload_id, mappings=[
        {"target_field": "name", "source_column": "Product", "approved": True},
        {"target_field": "stock", "source_column": "Stock", "approved": True},
    ])
    result = process_dataset(store.get_dataset(profile.upload_id), plan)
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        owner = repo.create_user(str(uuid4()))
        dataset = repo.create_dataset(owner.id, "inventory", expiry())
        version = register_version(repo, owner_id=owner.id, dataset_id=dataset.id, version=1,
                                   profile=profile, content=data)
    return dict(owner_id=owner.id, version_id=version.id, mapping_number=1,
                completed=result, artifacts={"cleaned.csv": (uuid4(), 100)})


def test_connectivity_readiness_and_pool_release(engine, empty_database, monkeypatch):
    client = TestClient(app)
    monkeypatch.setattr(db, "get_engine", lambda: empty_database)
    assert client.get("/api/ready").status_code == 503
    assert client.get("/api/health").json() == {"status": "ok"}
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    assert client.get("/api/ready").json() == {"status": "ok", "database": "ready"}
    with transaction(engine) as session:
        assert session.scalar(text("SELECT current_database()")).startswith("formadata_test_")
    assert engine.pool.checkedout() == empty_database.pool.checkedout() == 0


def test_metadata_lineage_crud_and_cascades(engine, source):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        run = record_approved_run(repo, **source)
        version = repo.version(source["owner_id"], source["version_id"])
        repo.rename(version.owner_id, version.dataset_id, "updated")
        assert version.created_at.tzinfo and version.row_count == 2
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        assert repo.dataset(version.owner_id, version.dataset_id).label == "updated"
        approval = session.get(MappingApproval, run.approval_id)
        assert approval.approved_by == version.owner_id
        mapping = session.get(MappingVersion, approval.mapping_version_id)
        assert mapping.dataset_version_id == version.id
        assert mapping.selections[1] == {"target_field": "stock", "source_column": "Stock"}
        summary = session.scalars(select(ValidationSummary).filter_by(run_id=run.id)).one()
        assert (summary.accepted_rows, summary.quarantined_rows, summary.quarantine_count) == (1, 1, 1)
        artifact = session.scalars(select(ExportArtifact).filter_by(run_id=run.id)).one()
        assert artifact.storage_key == source["artifacts"]["cleaned.csv"][0]
        events = session.scalars(select(AuditEvent).filter_by(dataset_id=version.dataset_id)).all()
        assert {event.action for event in events} == {"mapping.approved", "run.completed"}
        repo.delete(version.owner_id, version.dataset_id)
    with transaction(engine) as session:
        assert session.get(User, version.owner_id)
        assert session.get(Dataset, version.dataset_id) is None
        for record in (version, mapping, approval, run, summary, artifact, *events):
            assert session.get(type(record), record.id) is None


def test_owner_scoped_repository_and_foreign_keys(engine, source):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        other = repo.create_user(str(uuid4()))
        run = record_approved_run(repo, **source)
        approval = session.get(MappingApproval, run.approval_id)
        version = repo.version(source["owner_id"], source["version_id"])
        with pytest.raises(NoResultFound):
            repo.version(other.id, version.id)
        with pytest.raises(NoResultFound):
            repo.delete(other.id, version.dataset_id)
    with pytest.raises(IntegrityError, match="fk_mapping_approvals_mapping_version_id"):
        with transaction(engine) as session:
            session.get(MappingApproval, approval.id).approved_by = other.id
    with pytest.raises(IntegrityError, match="fk_datasets_owner_id"):
        with transaction(engine) as session:
            session.delete(session.get(User, source["owner_id"]))


def test_new_version_does_not_replace_prior_approval(engine, source):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        first = record_approved_run(repo, **source)
        source["mapping_number"] = 2
        source["artifacts"] = {"cleaned.csv": (uuid4(), 120)}
        first_plan = source["completed"].plan
        plan = ProcessRequest(upload_id=first_plan.upload_id, mappings=first_plan.mappings[:1])
        source["completed"] = process_dataset(store.get_dataset(plan.upload_id), plan)
        second = record_approved_run(repo, **source)
        assert first.approval_id != second.approval_id
        assert session.scalars(select(MappingVersion.version).filter_by(
            dataset_version_id=source["version_id"]).order_by(MappingVersion.version)).all() == [1, 2]


@pytest.mark.parametrize("change,constraint", [
    ({"version": 0}, "ck_dataset_versions_version"),
    ({"version": 1}, "uq_dataset_versions_dataset_id_version"),
    ({"row_count": -1}, "ck_dataset_versions_size"),
    ({"source_sha256": "broken"}, "ck_dataset_versions_digest"),
    ({"owner_id": None}, "fk_dataset_versions_dataset_id"),
])
def test_source_constraints(engine, source, change, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        with transaction(engine) as session:
            repo = MetadataRepository(session)
            v = repo.version(source["owner_id"], source["version_id"])
            values = dict(dataset_id=v.dataset_id, owner_id=v.owner_id, version=2, source_sha256="0" * 64,
                          byte_count=100, row_count=2, column_count=2)
            values.update(change)
            if not values["owner_id"]:
                values["owner_id"] = repo.create_user(str(uuid4())).id
            repo.insert(DatasetVersion(**values))


@pytest.mark.parametrize("entity,constraint", [
    ("approval", "uq_mapping_approvals_mapping_version_id"),
    ("mapping", "uq_mapping_versions_dataset_version_id_version"),
    ("summary", "ck_validation_summaries_accounting"),
    ("run", "ck_processing_runs_lifecycle"),
    ("artifact", "uq_export_artifacts_run_id_kind"),
    ("key", "uq_export_artifacts_storage_key"),
    ("audit", "fk_audit_events_dataset_id"),
    ("oversize", "ck_mapping_versions_bounded_selections"),
])
def test_run_constraints(engine, source, entity, constraint):
    with pytest.raises(IntegrityError, match=constraint):
        with transaction(engine) as session:
            repo = MetadataRepository(session)
            run = record_approved_run(repo, **source)
            approval = session.get(MappingApproval, run.approval_id)
            if entity == "approval":
                repo.insert(MappingApproval(mapping_version_id=approval.mapping_version_id,
                                            approved_by=source["owner_id"]))
            elif entity == "key":
                repo.insert(ExportArtifact(run_id=run.id, kind="validation.json", byte_count=7,
                                           storage_key=source["artifacts"]["cleaned.csv"][0], expires_at=expiry()))
            elif entity == "mapping":
                record_approved_run(repo, **source)
            elif entity == "summary":
                session.scalars(select(ValidationSummary).filter_by(run_id=run.id)).one().accepted_rows = 7
            elif entity == "run":
                run.finished_at = None
            elif entity == "audit":
                repo.insert(AuditEvent(dataset_id=uuid4(), actor_id=source["owner_id"], action="run.completed"))
            elif entity == "oversize":
                session.get(MappingVersion, approval.mapping_version_id).selections = [{"value": "X" * 33000}]
            else:
                repo.insert(ExportArtifact(run_id=run.id, kind="cleaned.csv", byte_count=7,
                                           storage_key=uuid4(), expires_at=expiry()))


def test_late_failure_rolls_back_entire_run(engine, source):
    source["artifacts"]["invalid"] = (uuid4(), 20)
    with pytest.raises(IntegrityError, match="ck_export_artifacts_kind"):
        with transaction(engine) as session:
            record_approved_run(MetadataRepository(session), **source)
    with transaction(engine) as session:
        version = session.get(DatasetVersion, source["version_id"])
        assert session.scalar(select(func.count()).select_from(MappingVersion).filter_by(
            dataset_version_id=version.id)) == 0
        assert not session.scalar(select(AuditEvent).filter_by(dataset_id=version.dataset_id))


def test_wrong_source_and_missing_name_fail_before_recording(engine, source):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        plan = source["completed"].plan
        dataset = store.get_dataset(plan.upload_id)
        with pytest.raises(InvalidPlan):
            process_dataset(dataset, ProcessRequest(upload_id=str(uuid4()), mappings=plan.mappings))
        with pytest.raises(InvalidPlan):
            process_dataset(dataset, ProcessRequest(upload_id=plan.upload_id, mappings=plan.mappings[1:]))
        other = parse_csv(b"Product,Stock\nOther,1\nTest,2\n", "other.csv", 10, 10)
        other_plan = ProcessRequest(upload_id=other.upload_id, mappings=plan.mappings)
        source["completed"] = process_dataset(store.get_dataset(other.upload_id), other_plan)
        with pytest.raises(ValueError, match="disagree"):
            record_approved_run(repo, **source)
        assert not session.scalar(select(MappingVersion).filter_by(dataset_version_id=source["version_id"]))


def test_duplicate_subject_rolls_back_and_next_transaction_works(engine):
    subject = str(uuid4())
    with pytest.raises(IntegrityError, match="uq_users_subject"):
        with transaction(engine) as session:
            repo = MetadataRepository(session)
            repo.create_user(subject)
            repo.create_user(subject)
    with transaction(engine) as session:
        assert MetadataRepository(session).create_user(subject).id


def test_completed_process_cannot_be_recorded_as_a_second_run(engine, source):
    with transaction(engine) as session:
        record_approved_run(MetadataRepository(session), **source)
    source["mapping_number"] = 2
    source["artifacts"] = {}
    with pytest.raises(IntegrityError, match="pk_processing_runs"):
        with transaction(engine) as session:
            record_approved_run(MetadataRepository(session), **source)


def test_database_request_failure_rolls_back_and_releases_session(engine, monkeypatch):
    # This isolated app exercises dependency teardown without exposing any write route in FormaData.
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    api = FastAPI()
    subject = str(uuid4())

    @api.post("/probe")
    def probe(session=Depends(db.request_session)):
        MetadataRepository(session).create_user(subject)
        raise HTTPException(status_code=409, detail="Simulated business conflict")

    with TestClient(api) as client:
        assert client.post("/probe").status_code == 409
    assert engine.pool.checkedout() == 0
    with transaction(engine) as session:
        assert session.scalar(select(User).filter_by(subject=subject)) is None


def test_expired_dataset_blocks_lookup_but_allows_owner_cleanup(engine, source):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        version = repo.version(source["owner_id"], source["version_id"])
        dataset = repo.dataset(version.owner_id, version.dataset_id)
        dataset.created_at = datetime.now(timezone.utc) - timedelta(days=2)
        dataset.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        with pytest.raises(NoResultFound):
            repo.dataset(dataset.owner_id, dataset.id)
        with pytest.raises(NoResultFound):
            record_approved_run(repo, **source)
        repo.delete(dataset.owner_id, dataset.id)
    with transaction(engine) as session:
        assert session.get(DatasetVersion, version.id) is None


def test_concurrent_version_claim_has_one_winner(engine, source):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    gate = Barrier(2, timeout=10)

    def claim():
        try:
            with transaction(engine) as session:
                repo = MetadataRepository(session)
                v = repo.version(source["owner_id"], source["version_id"])
                gate.wait()
                repo.insert(DatasetVersion(dataset_id=v.dataset_id, owner_id=v.owner_id, version=2,
                                           source_sha256="f" * 64, row_count=1, column_count=1, byte_count=5))
            return "created"
        except IntegrityError as error:
            assert error.orig.diag.constraint_name == "uq_dataset_versions_dataset_id_version"
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: claim(), range(2))) == ["conflict", "created"]
    assert engine.pool.checkedout() == 0


def test_expiry_requires_timezone(engine):
    with transaction(engine) as session:
        repo = MetadataRepository(session)
        owner = repo.create_user(str(uuid4()))
        with pytest.raises(ValueError, match="timezone"):
            repo.create_dataset(owner.id, "invalid", expiry().replace(tzinfo=None))


def test_cross_owner_event_rejected_by_postgres(engine, source):
    with pytest.raises(IntegrityError, match="fk_audit_events_dataset_id"):
        with transaction(engine) as session:
            repo = MetadataRepository(session)
            other = repo.create_user(str(uuid4()))
            v = repo.version(source["owner_id"], source["version_id"])
            repo.insert(AuditEvent(dataset_id=v.dataset_id, actor_id=other.id, action="mapping.approved"))


def test_run_requires_real_approval(engine):
    with pytest.raises(IntegrityError, match="fk_processing_runs_approval_id"):
        with transaction(engine) as session:
            session.add(ProcessingRun(approval_id=uuid4(), status="running", rules_version="v1"))
    assert engine.pool.checkedout() == 0
