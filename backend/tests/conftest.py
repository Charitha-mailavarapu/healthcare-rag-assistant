import os
import tempfile

# An empty database for every test run. Your own data is never touched.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "")
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="rag-test-")
os.environ["SECRET_KEY"] = "test-secret-that-is-long-enough-for-hs256"
os.environ["LLM_MODEL"] = ""
os.environ["EMBED_MODEL"] = ""
os.environ["GUEST_ACCESS"] = "false"
os.environ["GOOGLE_CLIENT_ID"] = ""
os.environ["ALLOWED_ORIGINS"] = "https://front.example"
os.environ["DAILY_AI_QUESTIONS"] = "0"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.db import Attempt, Document, QuestionLog, engine, prepare_database  # noqa: E402
from app.main import _answers, app  # noqa: E402
from app.seed import add_samples, add_users  # noqa: E402

PASSWORD = "correct horse"


@pytest.fixture(scope="session", autouse=True)
def library():
    prepare_database()
    add_users(PASSWORD)
    add_samples()


@pytest.fixture
def client():
    _answers.clear()
    with Session(engine) as session:
        session.execute(delete(QuestionLog))
        session.execute(delete(Attempt))
        session.commit()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def login(client):
    def _login(role: str) -> dict[str, str]:
        form = {"username": f"{role}@example.com", "password": PASSWORD}
        response = client.post("/api/login", data=form)
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _login


@pytest.fixture
def document_id():
    def _find(title: str):
        with Session(engine) as session:
            return session.scalar(select(Document.id).where(Document.title == title))

    return _find
