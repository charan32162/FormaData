"""One lazy, bounded engine per process. Each unit of work owns a fresh session."""
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session

from app.config import Settings, get_settings


def build_engine(settings: Settings) -> Engine:
    if not settings.formadata_db_password:
        raise ValueError("Set FORMADATA_DB_PASSWORD to enable PostgreSQL.")
    url = URL.create(
        "postgresql+psycopg",
        host=settings.formadata_db_host,
        port=settings.formadata_db_port,
        username=settings.formadata_db_user,
        password=settings.formadata_db_password.get_secret_value(),
        database=settings.formadata_db_name,
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.formadata_db_pool_size,
        max_overflow=settings.formadata_db_max_overflow,
        pool_timeout=settings.formadata_db_timeout,
        connect_args={"connect_timeout": settings.formadata_db_timeout},
        hide_parameters=True,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine | None:
    settings = get_settings()
    return build_engine(settings) if settings.formadata_db_password else None


@contextmanager
def transaction(engine: Engine) -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session, session.begin():
        yield session


def request_session() -> Iterator[Session | None]:
    engine = get_engine()
    if engine is None:
        yield None
        return
    with transaction(engine) as session:
        yield session
