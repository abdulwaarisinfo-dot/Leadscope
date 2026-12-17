import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["MONGODB_URI"] = "mongomock://"
os.environ["MONGODB_DB"] = "leadscope_test"
os.environ["DATABASE_URL"] = ""
os.environ["LEGACY_DATABASE_URL"] = ""
os.environ["ANALYZE_INLINE"] = "true"
os.environ["APP_PASSWORD"] = ""
os.environ["SECRET_KEY"] = "test-secret"
for k in ("LLM_PROVIDER", "LLM_MODEL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "APOLLO_API_KEY"):
    os.environ[k] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.store import get_database  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    from app import security

    security._attempts.clear()
    d = get_database()
    for name in d.list_collection_names():
        d.drop_collection(name)
    yield


@pytest.fixture()
def anon():
    """A browser with no account."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def client():
    """A browser signed in as the first (admin) account."""
    with TestClient(app) as c:
        r = c.post("/api/auth/signup", json={"name": "Test User", "email": "owner@example.com", "password": "correct-horse-1"})
        assert r.status_code == 200, r.text
        yield c


def make_client(email: str = "second@example.com") -> TestClient:
    """Another signed-in browser (a second account) against the same app."""
    c = TestClient(app)
    c.__enter__()
    r = c.post("/api/auth/signup", json={"name": "Other", "email": email, "password": "correct-horse-2"})
    assert r.status_code == 200, r.text
    return c


PROFILE_TEXT = """Sara Khan
Head of Operations at Brightline Dental
Lahore, Pakistan
About: Running a 4-clinic dental group. Looking to cut missed calls and no-shows.
https://brightlinedental.example"""
