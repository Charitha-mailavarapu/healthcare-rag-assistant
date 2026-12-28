import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.orm import Session

from app import auth, library
from app.ai import AiUnavailable, DemoEmbedder, get_embedder
from app.auth import create_token
from app.config import settings
from app.db import Audience, Document, User, engine
from app.main import ClaimOut, app

REFILLS = {"question": "How long do refills take?"}


@pytest.fixture
def add(client, login):
    """Adds a file as a manager and removes it after the test."""
    added = []

    def _add(content, title="Test file", audience="everyone"):
        response = client.post(
            "/api/documents",
            files={"file": ("test.txt", content)},
            data={"title": title, "audience": audience},
            headers=login("manager"),
        )
        if response.is_success:
            added.append(response.json()["id"])
        return response

    yield _add
    for document_id in added:
        client.delete(f"/api/documents/{document_id}", headers=login("manager"))


def find(client, headers, title):
    listed = client.get("/api/documents", headers=headers).json()
    return next((d for d in listed if d["title"] == title), None)


def test_answer_points_to_the_exact_words_on_the_page(client, login):
    headers = login("staff")
    body = client.post("/api/ask", json=REFILLS, headers=headers).json()
    assert body["status"] == "answered"
    claim = body["claims"][0]
    page = client.get(
        f"/api/documents/{claim['document_id']}/pages/{claim['page']}", headers=headers
    ).json()
    assert page["text"][claim["start"] : claim["end"]] == claim["quote"]
    assert "3 business days" in " ".join(claim["quote"].split())


def test_unknown_topic_is_not_answered(client, login):
    question = {"question": "Which insurance plans are accepted?"}
    body = client.post("/api/ask", json=question, headers=login("staff")).json()
    assert (body["status"], body["claims"]) == ("no_answer", [])


def test_new_file_can_be_searched_then_deleted(client, login, add):
    headers = login("staff")
    question = {"question": "Where are the spare parking permits?"}
    assert client.post("/api/ask", json=question, headers=headers).json()["claims"] == []
    assert add(b"Spare parking permits are in the green drawer.", "Parking").status_code == 202
    body = client.post("/api/ask", json=question, headers=headers).json()
    assert "green drawer" in body["claims"][0]["quote"]
    found = find(client, headers, "Parking")
    client.delete(f"/api/documents/{found['id']}", headers=login("manager"))
    assert client.post("/api/ask", json=question, headers=headers).json()["claims"] == []


def test_uploads_are_checked(add, monkeypatch):
    assert add(b"The same file twice is refused.").status_code == 202
    assert add(b"The same file twice is refused.").status_code == 409
    assert add(b"\x89PNG\x00\xff").status_code == 422
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    assert add(b"Too big now.").status_code == 413


def test_failed_files_are_explained_to_managers_and_hidden_from_staff(client, login, add):
    class BrokenEmbedder(DemoEmbedder):
        def documents(self, texts):
            raise AiUnavailable("The search model did not respond.")

    app.dependency_overrides[get_embedder] = BrokenEmbedder
    add(b"This one will not work.", "Broken")
    item = find(client, login("manager"), "Broken")
    assert (item["status"], item["problem"]) == ("failed", "The search model did not respond.")
    assert find(client, login("staff"), "Broken") is None


def test_restart_marks_unfinished_files_as_failed(client, login):
    with Session(engine) as session:
        content = b"Never finished."
        new = library.register(session, content, "a.txt", "Unfinished", Audience.EVERYONE, None)
    library.fail_interrupted()
    try:
        assert "restarted" in find(client, login("manager"), "Unfinished")["problem"]
    finally:
        client.delete(f"/api/documents/{new}", headers=login("manager"))


def test_files_are_never_served_as_web_pages(client, login, add):
    new = add(b"<script>alert(1)</script> Hello there.", "Tricky").json()["id"]
    response = client.get(f"/api/documents/{new}/file", headers=login("staff"))
    assert response.headers["content-type"].startswith("text/plain")
    assert response.headers["x-content-type-options"] == "nosniff"


def test_switching_the_search_model_reindexes(client):
    class OtherEmbedder(DemoEmbedder):
        name = "other"

    assert library.needs_reindex(DemoEmbedder()) == []
    with Session(engine) as session:
        assert len(library.needs_reindex(OtherEmbedder())) == session.query(Document).count()


def test_history_is_private_and_activity_shows_everyone(client, login):
    client.post("/api/ask", json=REFILLS, headers=login("staff"))
    assert len(client.get("/api/history", headers=login("staff")).json()) == 1
    assert client.get("/api/history", headers=login("manager")).json() == []
    entry = client.get("/api/activity", headers=login("manager")).json()[0]
    assert (entry["email"], entry["claims"]) == ("staff@example.com", 1)


def test_question_limit(client, login):
    headers = login("staff")
    for _ in range(settings.questions_per_minute):
        assert client.post("/api/ask", json=REFILLS, headers=headers).is_success
    assert client.post("/api/ask", json=REFILLS, headers=headers).status_code == 429


def attempt(client, password, email="staff@example.com"):
    return client.post("/api/login", data={"username": email, "password": password}).status_code


def test_wrong_passwords_lock_sign_in(client):
    for _ in range(settings.login_failures_allowed):
        assert attempt(client, "wrong") == 401
    assert attempt(client, "correct horse", " STAFF@example.com ") == 429
    assert attempt(client, "correct horse", "manager@example.com") == 200


def test_success_clears_the_count(client):
    for _ in range(3):
        for _ in range(settings.login_failures_allowed - 1):
            assert attempt(client, "wrong") == 401
        assert attempt(client, "correct horse") == 200


def test_parallel_guesses_cannot_slip_through(client, monkeypatch):
    checked = []
    real = auth.passwords

    class Counting:
        def verify(self, password, hashed):
            checked.append(password)
            return real.verify(password, hashed)

    monkeypatch.setattr(auth, "passwords", Counting())
    with ThreadPoolExecutor(20) as pool:
        codes = list(pool.map(lambda _: attempt(client, "wrong"), range(20)))
    assert len(checked) == settings.login_failures_allowed
    assert codes.count(429) == 20 - settings.login_failures_allowed


def test_token_of_a_removed_user_never_matches_a_new_one(client):
    with Session(engine, expire_on_commit=False) as session:
        user = User(email="gone@example.com", password_hash="x", role="staff")
        session.add(user)
        session.commit()
        token = create_token(user)
        session.delete(user)
        session.commit()
        session.add(User(email="gone@example.com", password_hash="x", role="staff"))
        session.commit()
    assert client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


@pytest.mark.parametrize(("year", "old"), [(2003, True), (2026, False)])
def test_old_documents_carry_a_warning(client, login, year, old):
    claim = ClaimOut(
        text="",
        quote="",
        document_id=uuid.uuid4(),
        title="",
        published=year,
        page=1,
        start=0,
        end=0,
    )
    assert claim.model_dump()["old"] is old
    listed = client.get("/api/documents", headers=login("staff")).json()
    assert year in {item["published"] for item in listed}


def test_unknown_year_gives_no_warning(client, login, add):
    add(b"Spare parking permits are in the green drawer.", "Parking")
    question = {"question": "Where are the spare parking permits?"}
    claim = client.post("/api/ask", json=question, headers=login("staff")).json()["claims"][0]
    assert (claim["published"], claim["old"]) == (None, False)
