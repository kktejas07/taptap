"""A backup made the way Dokploy makes it restores into an empty database, and damage is noticed."""
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from helpers import auth, make_merchant, pay, simulate
from sqlalchemy import create_engine, text

from app import migrate
from app.db import normalise_url

HEAD = ScriptDirectory.from_config(Config(str(migrate.INI))).get_current_head()
PG = os.environ.get("TAPPAY_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not (PG and shutil.which("pg_dump")), reason="needs PostgreSQL and its command line tools")

spec = importlib.util.spec_from_file_location("check_backup", Path(__file__).parent.parent / "scripts" / "check_backup.py")
check_backup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check_backup)


@pytest.fixture
def empty():
    root = create_engine(normalise_url(PG), isolation_level="AUTOCOMMIT")
    with root.connect() as c:
        c.execute(text("DROP DATABASE IF EXISTS restore_test"))
        c.execute(text("CREATE DATABASE restore_test"))
        c.execute(text("DROP TABLE IF EXISTS alembic_version"))  # the tests build the tables without migrations
        c.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) PRIMARY KEY)"))
        c.execute(text("INSERT INTO alembic_version VALUES (:head)"), {"head": HEAD})
    yield PG.rsplit("/", 1)[0] + "/restore_test"
    with root.connect() as c:
        c.execute(text("DROP DATABASE restore_test WITH (FORCE)"))
        c.execute(text("DROP TABLE alembic_version"))
    root.dispose()


def dump(tmp_path):
    out = tmp_path / "backup.sql.gz"
    subprocess.run(["bash", "-c", 'set -o pipefail; pg_dump -Fc --no-acl --no-owner "$0" | gzip > "$1"', PG, str(out)], check=True)
    return str(out)


def test_backup_restores_and_adds_up(client, tenant, tmp_path, empty, capsys):
    key = tenant["secret_key"]
    p = pay(client, key, make_merchant(client, key)["id"], 50000).json()
    simulate(client, key, p["id"], "captured")
    client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000}, headers=auth(key))

    assert check_backup.main([dump(tmp_path), "--into", empty]) == 0
    said = capsys.readouterr().out
    assert "1 payments, 1 refunds, 4 ledger entries" in said and "The backup is good." in said

    with pytest.raises(SystemExit, match="not empty"):  # the same command against a database in use touches nothing
        check_backup.main([dump(tmp_path), "--into", empty])


DOUBLE = """INSERT INTO ledger_entries (id, payment_id, refund_id, account, direction, amount_minor, currency, created_at)
            SELECT id || 'x', payment_id, refund_id, account, direction, amount_minor, currency, created_at FROM ledger_entries WHERE refund_id IS NULL"""


@pytest.mark.parametrize("damage, complaint", [
    ("DELETE FROM ledger_entries WHERE direction = 'debit'", "every ledger posting nets to zero"),
    (DOUBLE, "every payment is in the ledger once"),
    ("UPDATE ledger_entries SET amount_minor = 7 WHERE refund_id IS NULL", "every payment is in the ledger once"),
    ("DELETE FROM ledger_entries WHERE refund_id IS NOT NULL", "every refund is in the ledger once"),
    ("UPDATE ledger_entries SET refund_id = 'ref_gone' WHERE refund_id IS NOT NULL", "the ledger names no refund that is missing"),
])
def test_money_that_does_not_add_up_and_broken_files_are_noticed(client, tenant, tmp_path, empty, capsys, damage, complaint):
    from app.db import engine
    key = tenant["secret_key"]
    p = pay(client, key, make_merchant(client, key)["id"], 50000).json()
    simulate(client, key, p["id"], "captured")
    broken = tmp_path / "broken.sql.gz"
    broken.write_bytes(b"not a backup")
    with pytest.raises(SystemExit, match="could not be restored"):
        check_backup.main([str(broken), "--into", empty])
    client.post("/v1/refunds", json={"payment_id": p["id"], "amount_minor": 1000}, headers=auth(key))
    with engine.begin() as c:
        c.execute(text(damage))
    assert check_backup.main([dump(tmp_path), "--into", empty]) == 1
    assert f"WRONG  {complaint}" in capsys.readouterr().out


def test_a_backup_without_payments_is_not_called_good(client, tenant, tmp_path, empty, capsys):
    assert check_backup.main([dump(tmp_path), "--into", empty]) == 1
    out = capsys.readouterr().out
    assert "no payments in it" in out and "The backup is good" not in out
