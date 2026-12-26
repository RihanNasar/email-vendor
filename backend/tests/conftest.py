import os
import tempfile

# Must be set before anything imports app.core.config.
_dir = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_dir}/test.db")
os.environ["ENABLE_WORKER"] = "false"
os.environ["OPENAI_API_KEY"] = ""
os.environ["EMAIL_ADDRESS"] = ""
os.environ["EMAIL_PASSWORD"] = ""

import bcrypt  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.api import settings as settings_api  # noqa: E402
from app.api import system  # noqa: E402
from app.core import security, tenancy  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.domain import models, settings_store  # noqa: E402
from app.main import app  # noqa: E402

# Full-strength hashing would take most of the run.
_gensalt = bcrypt.gensalt
bcrypt.gensalt = lambda rounds=4: _gensalt(rounds)


@pytest.fixture(scope="session", autouse=True)
def _tables():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def _empty_tables():
    names = [t.name for t in Base.metadata.tables.values()]
    with engine.connect() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text(f"TRUNCATE {', '.join(names)} RESTART IDENTITY CASCADE"))
        else:
            conn.execute(text("PRAGMA foreign_keys=OFF"))  # only works outside a transaction
            for name in names:
                conn.execute(text(f"DELETE FROM {name}"))
        conn.commit()
        if conn.dialect.name == "sqlite":
            conn.execute(text("PRAGMA foreign_keys=ON"))


@pytest.fixture(autouse=True)
def _clean_database(_tables):
    _empty_tables()
    with SessionLocal() as session:
        session.add(models.Workspace(name="Test company"))  # gets id 1
        session.commit()
    settings_store._secret_cache.clear()
    for limiter in (
        security.login_limiter,
        security.login_total_limiter,
        security.signup_limiter,
        security.public_limiter,
        security.public_write_limiter,
        system.key_limiter,
        system.wrong_key_limiter,
        settings_api.sign_in_limiter,
    ):
        limiter.hits.clear()
    yield


WORKSPACE = 1


@pytest.fixture
def db():
    with SessionLocal() as session:
        tenancy.use(session, WORKSPACE)
        yield session


@pytest.fixture
def scoped():
    """For code that opens its own sessions, as the worker does."""
    with tenancy.scope(WORKSPACE):
        yield


def make_user(db, role="owner", login="owner@example.com", workspace_id=WORKSPACE):
    user = models.User(login=login, name=role.title(), password_hash=security.hash_password("a good password"))
    user.role = role
    db.add(models.Membership(workspace_id=workspace_id, user=user, role=role))
    db.commit()
    return user


def sign_in(db, user, workspace_id=WORKSPACE):
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {security.issue_token(db, user, workspace_id)}"
    return c


@pytest.fixture
def owner(db):
    return make_user(db)


@pytest.fixture
def client(db, owner):
    """Signed in as the owner. The app's startup (migrations, worker) does not run."""
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {security.issue_token(db, owner, WORKSPACE)}"
    return c


@pytest.fixture
def anon():
    return TestClient(app)
