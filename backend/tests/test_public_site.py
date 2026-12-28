"""The live version: visitors without a password, a daily limit, and saved answers."""

import pytest

from app.ai import DraftClaim, get_writer
from app.config import settings
from app.main import app

REFILLS = {"question": "How long do refills take?"}


class CountingWriter:
    name = "counting"

    def __init__(self):
        self.calls = 0

    def draft(self, question, sources, problem):
        self.calls += 1
        source = next(s for s in sources if "refills take up to" in s.text)
        return [DraftClaim("Up to 3 days.", source.number, "refills take up to 3 business days")]


@pytest.fixture
def writer(client):
    counting = CountingWriter()
    app.dependency_overrides[get_writer] = lambda: counting
    return counting


@pytest.fixture
def guest(client, monkeypatch):
    monkeypatch.setattr(settings, "guest_access", True)

    def _guest(role="manager"):
        response = client.post("/api/guest", json={"role": role})
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    return _guest


def test_guest_access_is_off_unless_switched_on(client):
    assert client.get("/api/site").json() == {"guest_access": False, "google_client_id": ""}
    assert client.post("/api/guest", json={"role": "manager"}).status_code == 404


def test_guest_manager_can_read_but_not_change(client, guest, document_id):
    headers = guest()
    secret = document_id("Billing Adjustments")
    assert client.get(f"/api/documents/{secret}/pages/1", headers=headers).is_success
    assert client.delete(f"/api/documents/{secret}", headers=headers).status_code == 403
    files = {"file": ("a.txt", b"Hello there.")}
    form = {"title": "A", "audience": "everyone"}
    assert client.post("/api/documents", files=files, data=form, headers=headers).status_code == 403


def test_guests_never_see_each_others_questions(client, guest, login):
    first, second = guest(), guest()
    client.post("/api/ask", json=REFILLS, headers=first)
    assert len(client.get("/api/activity", headers=first).json()) == 1
    assert client.get("/api/activity", headers=second).json() == []
    assert client.get("/api/history", headers=second).json() == []
    assert len(client.get("/api/activity", headers=login("manager")).json()) == 1


def test_a_guest_account_has_no_password(client, guest):
    email = client.get("/api/me", headers=guest()).json()["email"]
    for password in ("", "x"):
        form = {"username": email, "password": password}
        assert client.post("/api/login", data=form).status_code in (401, 422)


def test_one_address_cannot_make_endless_guests(client, guest, monkeypatch):
    monkeypatch.setattr(settings, "client_ip_header", "CF-Connecting-IP")
    role = {"role": "staff"}
    for _ in range(settings.guests_per_window):
        assert client.post(
            "/api/guest", json=role, headers={"CF-Connecting-IP": "203.0.113.1"}
        ).is_success
    again = client.post("/api/guest", json=role, headers={"CF-Connecting-IP": "203.0.113.1"})
    assert again.status_code == 429
    other = client.post("/api/guest", json=role, headers={"CF-Connecting-IP": "203.0.113.2"})
    assert other.is_success


def test_same_question_uses_the_ai_once(client, login, writer):
    for question in ("How long do refills take?", "  how long do  REFILLS take? "):
        body = client.post("/api/ask", json={"question": question}, headers=login("staff")).json()
        assert body["claims"][0]["text"] == "Up to 3 days."
    assert writer.calls == 1


def test_saved_answers_are_kept_apart_by_role(client, login, writer):
    client.post("/api/ask", json=REFILLS, headers=login("manager"))
    client.post("/api/ask", json=REFILLS, headers=login("staff"))
    assert writer.calls == 2


def test_saved_answers_are_dropped_when_the_library_changes(client, login, writer):
    client.post("/api/ask", json=REFILLS, headers=login("staff"))
    headers = login("manager")
    new = client.post(
        "/api/documents",
        files={"file": ("a.txt", b"Parking is behind the building.")},
        data={"title": "Parking", "audience": "everyone"},
        headers=headers,
    ).json()["id"]
    client.post("/api/ask", json=REFILLS, headers=login("staff"))
    client.delete(f"/api/documents/{new}", headers=headers)
    assert writer.calls == 2


def test_daily_limit_stops_the_ai_but_not_saved_answers(client, login, writer, monkeypatch):
    monkeypatch.setattr(settings, "daily_ai_questions", 1)
    headers = login("staff")
    assert client.post("/api/ask", json=REFILLS, headers=headers).is_success
    other = {"question": "How soon are refills done?"}
    refused = client.post("/api/ask", json=other, headers=headers)
    assert refused.status_code == 429
    assert "midnight UTC" in refused.json()["detail"]
    assert client.post("/api/ask", json=REFILLS, headers=headers).is_success
    assert writer.calls == 1
