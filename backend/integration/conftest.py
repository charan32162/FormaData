"""Integration tests own only the databases they create on the isolated test server."""
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.config import Settings
from app.db.session import build_engine


@pytest.fixture(scope="session")
def test_settings():
    # Never read a developer's .env for destructive migration tests.
    settings = Settings(_env_file=None)
    if (
        settings.formadata_db_host != "127.0.0.1"
        or settings.formadata_db_name != "formadata_test"
        or settings.formadata_db_user != "formadata_test"
        or not settings.formadata_db_password
    ):
        pytest.fail("Use a dedicated loopback formadata_test database and role. See docs/migrations.md.")
    return settings


@pytest.fixture
def empty_database(test_settings):
    yield from disposable_database(test_settings)


def disposable_database(test_settings):
    """A generated name, successful CREATE and fixed prefix scope all cleanup."""
    admin = build_engine(test_settings)
    name = "formadata_test_" + uuid4().hex
    try:
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            assert conn.scalar(text("SELECT current_database()")) == "formadata_test"
            conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        engine = build_engine(test_settings.model_copy(update={"formadata_db_name": name}))
        try:
            yield engine
        finally:
            engine.dispose()
            with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.exec_driver_sql(f'DROP DATABASE "{name}"')
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def migrate():
    return run_migration


def run_migration(engine, operation, *args):
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        operation(config, *args)


@pytest.fixture(scope="session")
def engine(test_settings):
    for db in disposable_database(test_settings):
        run_migration(db, command.upgrade, "head")
        yield db


def pytest_sessionfinish(session, exitstatus):
    # CI must exercise the entire PostgreSQL suite, including the real restart.
    import os

    if os.getenv("FORMADATA_REQUIRE_INTEGRATION") == "1" and exitstatus == 0:
        reporter = session.config.pluginmanager.get_plugin("terminalreporter")
        if not session.testscollected or len(reporter.stats.get("passed", [])) != session.testscollected:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED
