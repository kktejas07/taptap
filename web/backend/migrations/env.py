from alembic import context
from sqlalchemy import text

from app.models import Base

LOCK_ID = 827_401  # any fixed number: two API containers starting together take turns


def run(connection) -> None:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True,
                      render_as_batch=connection.dialect.name == "sqlite")
    with context.begin_transaction():
        if connection.dialect.name == "postgresql":
            connection.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": LOCK_ID})
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline SQL output is not supported: the first migration has to look at the database")

given = context.config.attributes.get("connection")  # set by app/migrate.py
if given is not None:
    run(given)
else:
    from app.db import engine

    with engine.connect() as conn:
        run(conn)
