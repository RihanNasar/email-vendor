"""Starts the real migration against the real v1 schema, in its own process, on SQLite and PostgreSQL.

PostgreSQL runs only when TEST_POSTGRES_URL points at a server where databases can be created.
"""

import json
import os
import re
import sqlite3
import subprocess
import sys
import textwrap
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
V1_SCHEMA = (ROOT / "tests/fixtures/v1_schema.sql").read_text()
POSTGRES = os.environ.get("TEST_POSTGRES_URL")

T = "2025-10-01 09:00:00"
ROWS = [
    "INSERT INTO vendors (id,name,email,company,vendor_type,rating,active,created_at) VALUES "
    f"(1,'Lina Haddad','Lina@redseabrokers.example','Red Sea Brokers','customs_broker',4,true,'{T}'),"
    f"(2,'Old Partner','old@partner.example',NULL,'something else',0,false,'{T}')",
    "INSERT INTO custom_categories (id,name,description,keywords,color,active) VALUES "
    """(1,'VIP','Important accounts','["vip"]','#112233',true)""",
    "INSERT INTO emails (id,message_id,thread_id,sender_email,sender_name,subject,body,category,status,received_at,"
    "custom_category,attachment_count,attachment_info) VALUES "
    f"(1,'<a@acme.example>','<a@acme.example>','Sam@acme.example','Sam','Quote please','40ft to Jeddah','freight_quote','COMPLETED','{T}','VIP',1,"
    """'{"files":[{"filename":"packing.pdf","size":120,"content_type":"application/pdf"}]}'),"""
    "(2,'<b@acme.example>','<a@acme.example>','sam@acme.example','Sam','Re: Quote please','weight is 2 tons','freight_quote','COMPLETED','2025-10-02 09:00:00',NULL,0,NULL),"
    f"(3,'1234',NULL,'win@prize.example','Prize','You won','click','spam','COMPLETED','{T}',NULL,0,NULL),"
    f"(4,'1235',NULL,'lina@redseabrokers.example','Lina','Cleared','done','clearance_request','COMPLETED','{T}',NULL,0,'null')",
    "INSERT INTO email_responses (id,email_id,response_message_id,subject,body,sent_at) VALUES "
    "(1,1,'<r1@us.example>','Re: Quote please','What is the weight?','2025-10-01 10:00:00'),"
    "(2,1,NULL,'Re: Quote please','Second reply','2025-10-01 11:00:00')",
    "INSERT INTO clearance_jobs (id,email_id,vendor_id,recipient_city,recipient_country,sender_country,status,cargo_weight,"
    "package_description,transport_mode,bill_of_lading,estimated_arrival_date,vendor_reply_content,created_at,updated_at) VALUES "
    f"(1,1,1,'Jeddah','Saudi Arabia','China','customs_hold','2 tons','Tiles','ocean','MEDU123','2025-10-20 00:00:00','Docs missing','{T}','{T}'),"
    f"(2,4,NULL,NULL,NULL,NULL,'delivered','500 lbs',NULL,NULL,NULL,NULL,NULL,'{T}','{T}')",
    "INSERT INTO ai_usage_logs (id,operation_type,model,input_tokens,output_tokens,cost,email_id,timestamp) VALUES "
    f"(1,'classify','gpt-4o-mini',100,20,0.0001,1,'{T}')",
]


def _config_rows(password_hash: str) -> str:
    mail = {"email_address": "ops@fortunepro.example", "email_password": "mailbox-secret", "company_name": "Fortune Freight",
            "user_name": "Noor", "imap_server": "imap.example.com", "imap_port": 993}  # fmt: skip
    return (
        "INSERT INTO system_config (id,key,value) VALUES "
        f"(1,'email_config','{json.dumps(mail)}'),(2,'admin_username','\"fortunepro\"'),(3,'admin_password_hash','\"{password_hash}\"')"
    )


CHECK = textwrap.dedent("""
    import json
    from sqlalchemy import select, func, text
    from app.core.migrate import upgrade
    from app.core.db import SessionLocal, engine
    from app.core import legacy_import
    from app.domain import models as m, settings_store as s
    with SessionLocal() as db:
        before = legacy_import.fingerprint(db)
    upgrade(attempts=1); upgrade(attempts=1)
    from alembic.migration import MigrationContext
    from alembic.autogenerate import compare_metadata
    from app.core.db import Base
    from app.core import tenancy
    with SessionLocal() as db:
        tenancy.use(db, db.scalar(select(func.min(m.Workspace.id))) or 1)
        n = lambda model: db.scalar(select(func.count(model.id)))
        user = db.scalar(select(m.User))
        ship = db.scalar(select(m.Shipment).where(m.Shipment.legacy_id == 1))
        t = db.scalar(select(m.Thread).where(m.Thread.contact_email == "sam@acme.example"))
        with engine.connect() as c:
            ctx = MigrationContext.configure(c, opts={"compare_type": True, "include_object":
                lambda o, name, type_, reflected, to: not (type_ == "table" and reflected and to is None)})
            drift = [str(d) for d in compare_metadata(ctx, Base.metadata)]
        print(json.dumps({
            "same": before == legacy_import.fingerprint(db), "drift": drift,
            "counts": [n(m.Partner), n(m.Thread), n(m.Message), n(m.Shipment), n(m.Customer), n(m.File), n(m.AICall)],
            "user": user and [user.login, user.memberships[0].role, user.platform_admin, user.must_change_password],
            "mailbox": [s.mailbox(db).email_address, s.mailbox_password(db) if hasattr(s, "mailbox_password") else None],
            "company": s.company(db).company_name,
            "thread": t and [t.message_count, t.state, t.label.name if t.label else None, t.has_files, t.unread],
            "spam": db.scalar(select(m.Thread.state).where(m.Thread.category == "spam")),
            "shipment": ship and [ship.status, ship.weight_kg, ship.mode, ship.exception, ship.bl_no, str(ship.eta),
                                  sum(x.done_at is not None for x in ship.milestones), ship.partner.company],
            "stored": json.dumps([r.value for r in db.scalars(select(m.Setting))]),
        }))
""")


def _run(url: str, **env) -> dict:
    result = subprocess.run(
        [sys.executable, "-c", CHECK], cwd=ROOT, capture_output=True, text=True,
        env={**os.environ, "DATABASE_URL": url, "ADMIN_EMAIL": "", "ADMIN_PASSWORD": "", **env},
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-3000:]
    return json.loads(result.stdout.splitlines()[-1])


def _sqlite_v1(path: Path, rows: list[str]) -> None:
    conn = sqlite3.connect(path)
    for ddl in re.findall(r"CREATE TABLE .*?\n\);", V1_SCHEMA, re.S):
        conn.execute(re.sub(r"::[a-z ]+", "", ddl.replace("public.", "")))
    for row in rows:
        conn.execute(row)
    conn.commit()
    conn.close()


@pytest.fixture(params=["sqlite", "postgres"])
def make_db(request, tmp_path):
    """Returns a function giving the URL of a database holding these v1 rows (None: an empty database)."""
    if request.param == "sqlite":

        def make(rows):
            path = tmp_path / f"{uuid.uuid4().hex}.db"
            if rows is not None:
                _sqlite_v1(path, rows)
            return f"sqlite:///{path}"

        yield make
        return
    if not POSTGRES:
        pytest.skip("TEST_POSTGRES_URL is not set")
    import psycopg2

    server = psycopg2.connect(POSTGRES)
    server.autocommit = True
    names = []

    def make(rows):
        names.append(f"fp_test_{uuid.uuid4().hex[:12]}")
        server.cursor().execute(f"CREATE DATABASE {names[-1]}")
        url = f"{POSTGRES.rsplit('/', 1)[0]}/{names[-1]}"
        if rows is not None:
            conn = psycopg2.connect(url)
            schema = "\n".join(
                line for line in V1_SCHEMA.splitlines() if not line.startswith(("\\", "SET transaction"))
            )
            conn.cursor().execute(schema)
            conn.cursor().execute("SET search_path TO public")
            for row in rows:
                conn.cursor().execute(row)
            conn.commit()
            conn.close()
        return url

    yield make
    for name in names:
        server.cursor().execute(f"DROP DATABASE {name} WITH (FORCE)")
    server.close()


def test_fresh_database(make_db):
    got = _run(make_db(None), ADMIN_EMAIL="Boss@Example.com", ADMIN_PASSWORD="a long password")
    assert got["drift"] == []  # the migration builds exactly what the models describe
    assert got["counts"] == [0] * 7
    assert got["user"] == ["boss@example.com", "owner", True, False]


def test_v1_data_comes_across_once_and_stays_untouched(make_db):
    from app.core.legacy_import import V1_DEFAULT_PASSWORD
    from app.core.security import hash_password

    got = _run(make_db([*ROWS, _config_rows(hash_password(V1_DEFAULT_PASSWORD))]))
    assert got["same"], "the old tables were changed"
    assert got["drift"] == []
    # 4 mails + 2 replies; the running twice in CHECK must not double anything.
    assert got["counts"] == [2, 3, 6, 2, 1, 1, 1]
    assert got["user"] == ["fortunepro", "owner", True, True]
    assert got["mailbox"][0] == "ops@fortunepro.example"
    assert got["company"] == "Fortune Freight"
    assert "mailbox-secret" not in got["stored"]
    assert got["thread"] == [4, "done", "VIP", True, False]
    assert got["spam"] == "spam"
    assert got["shipment"] == ["customs", 2000, "sea", "Held at customs", "MEDU123", "2025-10-20", 4, "Red Sea Brokers"]


def test_v1_login_with_its_own_password_is_not_forced_to_change(make_db):
    from app.core.security import hash_password

    got = _run(make_db([*ROWS, _config_rows(hash_password("their own password"))]))
    assert got["user"] == ["fortunepro", "owner", True, False]


def test_empty_v1_database(make_db):
    got = _run(make_db([]))
    assert got["counts"] == [0] * 7
    assert got["user"] is None


# --- From one version of ours to the next -----------------------------------------------------

STEP_BY_STEP = textwrap.dedent("""
    import json
    from pathlib import Path
    from alembic import command
    from alembic.config import Config
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import text
    from app.core import migrate
    from app.core.db import engine

    config = Config()
    config.set_main_option("script_location", str(Path("app/migrations").resolve()))
    with engine.connect() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0001")
        now = "'2026-01-01 00:00:00'"
        yes, no = ("true", "false")
        conn.execute(text(f"INSERT INTO workspaces (id,name,active,created_at,updated_at) VALUES (1,'Acme',{yes},{now},{now})"))
        conn.execute(text("INSERT INTO users (id,login,name,platform_admin,password_hash,must_change_password,active,session_version,created_at,updated_at)"
                          f" VALUES (1,'a@acme.example','A',{no},'x',{no},{yes},1,{now},{now})"))
        conn.execute(text(f"INSERT INTO memberships (id,workspace_id,user_id,role,active,created_at,updated_at) VALUES (1,1,1,'owner',{yes},{now},{now})"))
        conn.execute(text("INSERT INTO customers (id,name,workspace_id,created_at,updated_at)"
                          f" VALUES (1,'Buyer',1,{now},{now})"))
        conn.commit()

    def count():
        with engine.connect() as c:
            return {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in ("workspaces", "users", "memberships", "customers")}

    migrate._upgrade_schema()
    after = count()
    with engine.connect() as conn:
        plan = conn.execute(text("SELECT plan, cancel_at_period_end FROM workspaces")).one()
        conn.commit()
        # The worst a migration can ask for: build the table that everything hangs on again.
        with migrate._no_cascade(conn):
            with Operations(MigrationContext.configure(conn)).batch_alter_table("workspaces", recreate="always" if conn.dialect.name == "sqlite" else "auto"):
                pass
            conn.commit()
        guard = conn.exec_driver_sql("PRAGMA foreign_keys").scalar() if conn.dialect.name == "sqlite" else 1
    print(json.dumps({"after": after, "rebuilt": count(), "plan": plan[0], "ending": bool(plan[1]), "guard": guard}))
""")  # fmt: skip


def test_nobody_loses_anything_between_versions(make_db):
    """A migration once rebuilt the companies on SQLite, and the cascade took every member and record with them."""
    result = subprocess.run(
        [sys.executable, "-c", STEP_BY_STEP], cwd=ROOT, capture_output=True, text=True,
        env={**os.environ, "DATABASE_URL": make_db(None), "ADMIN_EMAIL": "", "ADMIN_PASSWORD": ""},
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-3000:]
    out = json.loads(result.stdout.splitlines()[-1])
    one_each = {"workspaces": 1, "users": 1, "memberships": 1, "customers": 1}
    assert out["after"] == one_each and out["rebuilt"] == one_each
    assert (out["plan"], out["ending"], out["guard"]) == ("managed", False, 1)
