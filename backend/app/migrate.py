"""Bring the database up to the newest schema. Runs each time the API starts; does nothing when it is up to date."""
from pathlib import Path

from alembic import command
from alembic.config import Config

INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def upgrade(engine, revision: str = "head") -> None:
    """On PostgreSQL everything happens in one transaction: if a step fails, nothing has changed."""
    config = Config(str(INI))
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
        connection.commit()
