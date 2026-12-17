from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from .config import get_settings


def normalise_url(url: str) -> str:
    """Hosts hand out postgres:// or postgresql:// URLs; point them at the psycopg 3 driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def make_engine(url: str):
    url = normalise_url(url)
    if url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    return create_engine(url, pool_pre_ping=True)


def ensure_columns(engine, metadata) -> list[str]:
    """Add columns that exist in the models but not yet in the database (create_all only makes new tables).
    Only nullable columns are added, so this is safe to run at every start. Returns what it added."""
    from sqlalchemy import inspect, text
    from sqlalchemy.schema import CreateColumn

    added = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have or not col.nullable:
                    continue
                ddl = str(CreateColumn(col).compile(dialect=engine.dialect)).replace(" UNIQUE", "")
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN {ddl}'))
                added.append(f"{table.name}.{col.name}")
    return added


def relax_not_null(engine, metadata) -> list[str]:
    """PostgreSQL only: a column the models now allow to be empty is made nullable in an older database too."""
    from sqlalchemy import inspect, text

    if engine.dialect.name != "postgresql":
        return []
    done = []
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            live = {c["name"]: c for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.nullable and col.name in live and not live[col.name]["nullable"] and not col.primary_key:
                    conn.execute(text(f'ALTER TABLE "{table.name}" ALTER COLUMN "{col.name}" DROP NOT NULL'))
                    done.append(f"{table.name}.{col.name}")
    return done


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
