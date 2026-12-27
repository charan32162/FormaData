"""Alembic uses the same settings as the application and never stores a DSN."""
from alembic import context

from app.config import get_settings
from app.db.models import Base
from app.db.session import build_engine


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True,
                      compare_server_default=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    context.configure(dialect_name="postgresql", target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
elif context.config.attributes.get("connection") is not None:
    migrate(context.config.attributes["connection"])
else:
    engine = build_engine(get_settings())
    try:
        with engine.connect() as connection:
            migrate(connection)
    finally:
        engine.dispose()
