from alembic import command
from sqlalchemy import CheckConstraint, inspect, text

from app.db.models import Base
from app.db.repository import migration_head


def test_initial_upgrade_downgrade_and_upgrade_again(empty_database, migrate):
    db = empty_database
    assert not inspect(db).get_table_names()
    for cycle in range(2):
        migrate(db, command.upgrade, "head")
        migrate(db, command.upgrade, "head")
        with db.connect() as conn:
            assert conn.scalar(text("SELECT version_num FROM alembic_version")) == migration_head()
        migrate(db, command.check)
        inspector = inspect(db)
        assert set(inspector.get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}
        for table in Base.metadata.sorted_tables:
            assert {c.name for c in table.constraints if isinstance(c, CheckConstraint)} == {
                c["name"] for c in inspector.get_check_constraints(table.name)
            }
        if cycle == 0:
            migrate(db, command.downgrade, "base")
            assert inspect(db).get_table_names() == ["alembic_version"]


def test_drift_is_detected_in_disposable_database(empty_database, migrate):
    import pytest
    from alembic.util import CommandError

    migrate(empty_database, command.upgrade, "head")
    with empty_database.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE users ADD COLUMN unexpected integer")
    with pytest.raises(CommandError, match="upgrade operations"):
        migrate(empty_database, command.check)
