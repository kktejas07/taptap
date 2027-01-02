"""Migrations run on their own empty database: a SQLite file, or a separate schema on PostgreSQL."""
import os

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from app import migrate
from app.db import make_engine, normalise_url
from app.models import Base

PG = os.environ.get("TAPPAY_TEST_DATABASE_URL", "")


@pytest.fixture
def eng(tmp_path):
    if not PG:
        e = make_engine(f"sqlite:///{tmp_path / 'm.db'}")
        yield e
        e.dispose()
        return
    root = create_engine(normalise_url(PG))
    with root.begin() as c:
        c.execute(text("DROP SCHEMA IF EXISTS migration_test CASCADE"))
        c.execute(text("CREATE SCHEMA migration_test"))
    e = create_engine(normalise_url(PG), connect_args={"options": "-csearch_path=migration_test"})
    yield e
    e.dispose()
    with root.begin() as c:
        c.execute(text("DROP SCHEMA migration_test CASCADE"))
    root.dispose()


def differences(eng):
    with eng.connect() as c:
        return compare_metadata(MigrationContext.configure(c, opts={"compare_type": True}), Base.metadata)


def version(eng):
    with eng.connect() as c:
        return c.scalar(text("SELECT version_num FROM alembic_version"))


def head():
    return ScriptDirectory.from_config(Config(str(migrate.INI))).get_current_head()


def test_migrations_build_exactly_what_the_models_describe(eng):
    """Fails when a model changes without a migration: run `alembic revision --autogenerate -m "..."`."""
    migrate.upgrade(eng)
    assert differences(eng) == []
    assert version(eng) == head()


def test_running_again_changes_nothing(eng):
    migrate.upgrade(eng)
    with eng.begin() as c:
        c.execute(text("INSERT INTO tenants (id, name, type, created_at) VALUES ('ten_1', 'Shop', 'merchant', CURRENT_TIMESTAMP)"))
    migrate.upgrade(eng)
    with eng.connect() as c:
        assert c.scalar(text("SELECT name FROM tenants")) == "Shop"


def test_database_made_by_an_older_version_is_adopted_with_its_data(eng):
    # As older versions did: the tables from before migrations existed, with no alembic_version table.
    ScriptDirectory.from_config(Config(str(migrate.INI))).get_revision("0001").module.baseline.create_all(eng)
    with eng.begin() as c:
        c.execute(text("INSERT INTO tenants (id, name, type, created_at) VALUES ('ten_1', 'Old shop', 'merchant', CURRENT_TIMESTAMP)"))
        c.execute(text("DROP TABLE agent_cases"))                       # a table from a later release
        c.execute(text("DROP INDEX ix_users_phone"))
        c.execute(text("ALTER TABLE users DROP COLUMN phone"))          # a column and its index
        c.execute(text("ALTER TABLE merchants DROP COLUMN address"))
        if PG:
            c.execute(text("ALTER TABLE merchants ALTER COLUMN tax_id SET NOT NULL"))
    migrate.upgrade(eng)
    assert differences(eng) == []
    assert "ix_users_phone" in {i["name"] for i in inspect(eng).get_indexes("users")}
    with eng.connect() as c:
        assert c.scalar(text("SELECT name FROM tenants")) == "Old shop"
    assert version(eng) == head()
