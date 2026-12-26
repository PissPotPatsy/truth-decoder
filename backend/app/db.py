import sqlite3
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool  # one shared in-memory database
        return create_engine(url, **kwargs)
    return create_engine(url, pool_pre_ping=True)


def make_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)


def init_db(engine) -> None:
    from app import models  # noqa: F401  (register tables)

    Base.metadata.create_all(engine)
    migrate(engine)


def migrate(engine) -> list[str]:
    """Add columns that newer versions define but an existing database lacks.
    Additive only: never drops or alters data. New columns are nullable; an atlas record's category follows from its id."""
    from sqlalchemy import inspect, text

    added = []
    insp = inspect(engine)
    with engine.begin() as con:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name not in existing:
                    con.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(dialect=engine.dialect)}'))
                    added.append(f"{table.name}.{col.name}")
        # After every inspection: writing takes the lock that inspecting needs.
        if con.execute(text("SELECT 1 FROM site WHERE category IS NULL LIMIT 1")).first():
            con.execute(text("UPDATE site SET category = CASE WHEN site_id LIKE 'OBJ-%' THEN 'object' ELSE 'site' END WHERE category IS NULL"))
    return added


def backup_database(url: str) -> Path | None:
    """Copy a SQLite database to <name>-<date and time>.db beside it, safely even while the app is running.
    Returns the copy's path, or None when there is no SQLite file to copy. Raises OSError when there is or may be one
    that can't be copied, so that nobody goes on without a copy."""
    u = make_url(url)
    if u.get_backend_name() == "sqlite" and (u.database or "").startswith("file:"):
        raise OSError("TD_DATABASE_URL names the database as a file: address; write it as sqlite:/// and the path")
    path = Path(u.database or "")
    if u.get_backend_name() != "sqlite" or not path.is_file():
        return None
    copy = path.with_name(f"{path.stem}-{datetime.now():%Y%m%d-%H%M%S}.db").resolve()
    if copy.exists():
        raise OSError(f"{copy} already exists")
    src, dst = sqlite3.connect(path), sqlite3.connect(copy)
    try:
        src.backup(dst)
    except BaseException:
        dst.close()
        copy.unlink(missing_ok=True)
        raise
    finally:
        src.close()
        dst.close()
    return copy
