"""Prove that a database backup can be restored, and that the money in it adds up.

    python3 scripts/check_backup.py taptap-2027-01-05.sql.gz --into postgresql://postgres:pw@localhost:5432/restore_test

Takes the files Dokploy makes (`pg_dump -Fc | gzip`, named .sql.gz) and plain `pg_dump -Fc` files. Restores into an EMPTY
database that you create for the test, never the live one: it stops if the database has any table in it. Needs `pg_restore`
and `psql`, the same major version as the live server or newer. Exit code 0 means the backup is good: it restores, has payments in it, and they match the ledger.
"""
from __future__ import annotations

import argparse
import gzip
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from sqlalchemy import create_engine, inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import migrate  # noqa: E402
from app.db import normalise_url  # noqa: E402

COUNTS = ("merchants", "users", "payments", "refunds", "ledger_entries")
# Each query lists rows that must not exist.
MONEY = {
    "every ledger posting nets to zero": """
        SELECT payment_id, refund_id FROM ledger_entries GROUP BY payment_id, refund_id
        HAVING SUM(CASE direction WHEN 'debit' THEN amount_minor ELSE -amount_minor END) <> 0""",
    "every payment is in the ledger once, for its amount": """
        SELECT p.id FROM payments p LEFT JOIN ledger_entries l ON l.payment_id = p.id AND l.refund_id IS NULL
        AND l.account = 'provider_receivable' GROUP BY p.id, p.state, p.amount_minor
        HAVING COALESCE(SUM(CASE l.direction WHEN 'debit' THEN l.amount_minor ELSE -l.amount_minor END), 0)
        <> CASE WHEN p.state IN ('captured', 'partially_refunded', 'refunded') THEN p.amount_minor ELSE 0 END""",
    "every refund is in the ledger once, for its amount": """
        SELECT r.id FROM refunds r LEFT JOIN ledger_entries l ON l.refund_id = r.id AND l.account = 'provider_receivable'
        GROUP BY r.id, r.state, r.amount_minor
        HAVING COALESCE(SUM(CASE l.direction WHEN 'credit' THEN l.amount_minor ELSE -l.amount_minor END), 0)
        <> CASE WHEN r.state = 'succeeded' THEN r.amount_minor ELSE 0 END""",
    "the ledger names no refund that is missing": """
        SELECT refund_id FROM ledger_entries WHERE refund_id IS NOT NULL AND refund_id NOT IN (SELECT id FROM refunds)""",
    "refunded amounts match the refunds": """
        SELECT p.id FROM payments p LEFT JOIN refunds r ON r.payment_id = p.id AND r.state = 'succeeded'
        GROUP BY p.id, p.refunded_minor HAVING COALESCE(SUM(r.amount_minor), 0) <> p.refunded_minor""",
    "nothing is refunded beyond what was paid": "SELECT id FROM payments WHERE refunded_minor > amount_minor",
}


def restore(dump: Path, url: str) -> None:
    with tempfile.NamedTemporaryFile(suffix=".dump") as plain:
        with open(dump, "rb") as f:
            zipped = f.read(2) == b"\x1f\x8b"
        with (gzip.open if zipped else open)(dump, "rb") as src:
            shutil.copyfileobj(src, plain)
        plain.flush()
        # As one transaction, so a failed try leaves the test database empty and it can be used again.
        make = subprocess.Popen(["pg_restore", "--no-owner", "--no-acl", "-f", "-", plain.name], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        with tempfile.NamedTemporaryFile(suffix=".sql") as sql:
            settings = True
            for line in make.stdout:
                settings = settings and not line.startswith(b"CREATE ")
                if not (settings and line.startswith(b"SET transaction_timeout")):  # newer tools, older server: unknown there
                    sql.write(line)
            sql.flush()
            error = make.stderr.read().decode()
            if make.wait() == 0:
                libpq = url.replace("postgresql+psycopg://", "postgresql://")
                done = subprocess.run(["psql", "-X", "-q", "-1", "-v", "ON_ERROR_STOP=1", "-d", libpq, "-f", sql.name],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                if done.returncode == 0:
                    return
                error = done.stderr
    raise SystemExit(f"FAILED: the backup could not be restored\n{error.strip()}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dump", type=Path)
    ap.add_argument("--into", required=True, metavar="URL", help="an EMPTY test database")
    args = ap.parse_args(argv)
    url = normalise_url(args.into)
    engine = create_engine(url)
    if inspect(engine).get_table_names():
        raise SystemExit("STOPPED: that database is not empty. Create a new one just for this test. Nothing was changed.")

    restore(args.dump, url)
    if "payments" not in inspect(engine).get_table_names():
        raise SystemExit("FAILED: restored, but there is no payments table. Is this the right database?")
    migrate.upgrade(engine)  # as the API does when it starts on a restored database
    bad = 0
    with engine.connect() as c:
        print("Restored: " + ", ".join(f"{c.scalar(text(f'SELECT COUNT(*) FROM {t}'))} {t.replace('_', ' ')}" for t in COUNTS))
        print(f"Newest payment: {c.scalar(text('SELECT MAX(created_at) FROM payments')) or 'none'}  <- is this as recent as you expect?")
        for what, query in MONEY.items():
            rows = c.execute(text(query)).fetchall()
            print(f"{'ok    ' if not rows else 'WRONG '} {what}" + (f": {len(rows)} not, first {rows[0][0]}" if rows else ""))
            bad += bool(rows)
        empty = not c.scalar(text("SELECT COUNT(*) FROM payments"))
    if empty and not bad:
        print("The backup restores, but there are no payments in it, so there was no money to check. If shops have taken payments, this is not the right backup.")
        return 1
    print("The backup is good." if not bad else "The backup restores, but the money does not add up. Keep it, and look into the lines marked WRONG.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
