"""Brings the database up to date on startup: schema, then v1 data, then the first login."""

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, func, select, text

from app.core.config import settings
from app.core.db import SessionLocal, engine
from app.domain.models import User

log = logging.getLogger(__name__)
_LOCK_ID = 7_204_110


@contextmanager
def _no_cascade(conn: Connection) -> Iterator[None]:
    """SQLite changes some columns by building the table again and dropping the old one. With foreign keys on, that
    drop deletes every row that points at it: rebuilding the companies would empty the whole database."""
    if conn.dialect.name != "sqlite":
        yield
        return
    conn.commit()  # the switch does nothing inside a transaction
    conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
    conn.commit()
    try:
        yield
    finally:
        conn.rollback()
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        conn.commit()


def _upgrade_schema() -> None:
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "migrations"))
    with engine.connect() as conn:
        if conn.dialect.name == "postgresql":
            # Several workers start at once: one migrates, the rest wait for it.
            conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": _LOCK_ID})
            conn.commit()
        try:
            config.attributes["connection"] = conn
            with _no_cascade(conn):
                command.upgrade(config, "head")
                conn.commit()
            from app.core import legacy_import

            with SessionLocal() as db:
                legacy_import.run(db)
                _create_first_owner(db)
        finally:
            if conn.dialect.name == "postgresql":
                conn.rollback()
                conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _LOCK_ID})
                conn.commit()


def _create_first_owner(db) -> None:
    if not (settings.admin_email and settings.admin_password) or db.scalar(select(func.count(User.id))):
        return
    from app.services import workspaces

    name = settings.admin_email.split("@")[0].title()
    workspace = workspaces.create(db, "My company")
    owner = workspaces.add_person(
        db, workspace.id, login=settings.admin_email, name=name, password=settings.admin_password, role="owner",
        temporary=False,
    )  # fmt: skip
    owner.user.platform_admin = True
    db.commit()
    log.info("Created the first owner from ADMIN_EMAIL")


def upgrade(attempts: int = 5) -> None:
    """The database often starts a few seconds after we do. Waits a little, then fails loudly:
    v1 carried on without its tables and answered every request with an error."""
    from sqlalchemy.exc import OperationalError

    for attempt in range(1, attempts + 1):
        try:
            _upgrade_schema()
            return
        except OperationalError as e:
            if attempt == attempts:
                raise
            log.warning("Database not ready (%s), trying again", type(e.orig).__name__)
            time.sleep(2 * attempt)
