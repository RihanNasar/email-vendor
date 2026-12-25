import os
import tempfile

# Must be set before anything imports app.core.config.
_dir = tempfile.mkdtemp()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_dir}/test.db")
os.environ["ENABLE_WORKER"] = "false"
os.environ["OPENAI_API_KEY"] = ""
os.environ["EMAIL_ADDRESS"] = ""
os.environ["EMAIL_PASSWORD"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core import security  # noqa: E402
from app.core.db import Base, SessionLocal, engine  # noqa: E402
from app.domain import models, settings_store  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    settings_store._secret_cache.clear()
    for limiter in (security.login_limiter, security.login_total_limiter, security.public_limiter, security.public_write_limiter):
        limiter.hits.clear()
    yield


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


def make_user(db, role="owner", login="owner@example.com"):
    user = models.User(
        login=login, name=role.title(), role=role, password_hash=security.hash_password("a good password")
    )
    db.add(user)
    db.commit()
    return user


@pytest.fixture
def owner(db):
    return make_user(db)


@pytest.fixture
def client(db, owner):
    """Signed in as the owner. The app's startup (migrations, worker) does not run."""
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {security.issue_token(db, owner)}"
    return c


@pytest.fixture
def anon():
    return TestClient(app)
