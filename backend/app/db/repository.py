"""Internal PostgreSQL operations. The caller supplies the transaction and trusted identity."""
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import TypeVar
from uuid import UUID

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.db.models import Base, Dataset, DatasetVersion, User

T = TypeVar("T", bound=Base)


@lru_cache(maxsize=1)
def migration_head() -> str:
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    return ScriptDirectory.from_config(config).get_current_head()


def schema_ready(session: Session) -> bool:
    revisions = session.scalars(text("SELECT version_num FROM alembic_version")).all()
    if revisions != [migration_head()]:
        return False
    # A version stamp alone would miss a deleted table.
    tables = session.scalars(text(
        "SELECT tablename FROM pg_catalog.pg_tables WHERE schemaname = current_schema()"
    ))
    return set(Base.metadata.tables).issubset(tables)


class MetadataRepository:
    def __init__(self, session: Session):
        self.session = session

    def insert(self, record: T) -> T:
        self.session.add(record)
        self.session.flush()
        return record

    def create_user(self, subject: str) -> User:
        return self.insert(User(subject=subject))

    def create_dataset(self, owner_id: UUID, label: str, expires_at: datetime) -> Dataset:
        if expires_at.utcoffset() is None:
            raise ValueError("Dataset expiry requires a timezone.")
        return self.insert(Dataset(owner_id=owner_id, label=label, expires_at=expires_at))

    def dataset(self, owner_id: UUID, dataset_id: UUID) -> Dataset:
        return self.session.scalars(select(Dataset).where(
            Dataset.id == dataset_id, Dataset.owner_id == owner_id, Dataset.expires_at > func.statement_timestamp()
        )).one()

    def version(self, owner_id: UUID, version_id: UUID) -> DatasetVersion:
        return self.session.scalars(select(DatasetVersion).join(Dataset).where(
            DatasetVersion.id == version_id, DatasetVersion.owner_id == owner_id,
            Dataset.expires_at > func.statement_timestamp(),
        )).one()

    def rename(self, owner_id: UUID, dataset_id: UUID, label: str) -> None:
        self.dataset(owner_id, dataset_id).label = label
        self.session.flush()

    def delete(self, owner_id: UUID, dataset_id: UUID) -> None:
        # Expired metadata can still be removed by its owner.
        row = self.session.scalars(select(Dataset).where(
            Dataset.id == dataset_id, Dataset.owner_id == owner_id
        )).one()
        self.session.delete(row)
        self.session.flush()
