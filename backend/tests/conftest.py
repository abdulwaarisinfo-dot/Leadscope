import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["ANALYZE_INLINE"] = "true"
os.environ["APP_PASSWORD"] = ""
os.environ["SECRET_KEY"] = "test-secret"
for k in ("LLM_PROVIDER", "LLM_MODEL", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "APOLLO_API_KEY"):
    os.environ[k] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


PROFILE_TEXT = """Sara Khan
Head of Operations at Brightline Dental
Lahore, Pakistan
About: Running a 4-clinic dental group. Looking to cut missed calls and no-shows.
https://brightlinedental.example"""
