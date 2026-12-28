"""Google sign-in, tested with our own key pair in place of Google's."""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import auth
from app.config import settings
from app.db import AiDay, Attempt, User, engine

CLIENT_ID = "our-app.apps.googleusercontent.com"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(autouse=True)
def google(monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", CLIENT_ID)
    keys = SimpleNamespace(get_signing_key_from_jwt=lambda _: SimpleNamespace(key=KEY.public_key()))
    monkeypatch.setattr(auth, "_google_keys", lambda url: keys)
    yield
    with Session(engine) as session:
        session.execute(delete(User).where(User.google_id.is_not(None)))
        session.execute(delete(Attempt))
        session.execute(delete(AiDay))
        session.commit()


def note(key=KEY, algorithm="RS256", **changes):
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "1001",
        "email": "Ana@gmail.com",
        "email_verified": True,
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,
    } | changes
    return jwt.encode(claims, key, algorithm)


def enter(client, credential):
    return client.post("/api/google", json={"credential": credential})


def me(client, response):
    token = response.json()["access_token"]
    return client.get("/api/me", headers={"Authorization": f"Bearer {token}"}).json()


def test_a_new_person_becomes_staff_and_keeps_one_account(client):
    first = me(client, enter(client, note()))
    assert (first["email"], first["role"], first["guest"]) == ("ana@gmail.com", "staff", False)
    # Same Google id with a new email is the same person.
    assert (
        me(client, enter(client, note(email="ana.new@gmail.com")))["email"] == "ana.new@gmail.com"
    )
    with Session(engine) as session:
        assert session.query(User).where(User.google_id == "1001").count() == 1


@pytest.mark.parametrize(
    "credential",
    [
        note(key=OTHER_KEY),
        note(aud="another-app"),
        note(iss="https://evil.example"),
        note(exp=int(time.time()) - 120),
        note(email_verified=False),
        note(email_verified="true"),
        note(email=""),
        note(key="a" * 40, algorithm="HS256"),
        note(key=None, algorithm="none"),
        "nonsense",
    ],
    ids=[
        "wrong key",
        "for another app",
        "wrong sender",
        "expired",
        "email not confirmed",
        "text instead of true",
        "no email",
        "wrong kind of signature",
        "no signature",
        "not a token",
    ],
)
def test_bad_notes_are_refused(client, credential):
    assert enter(client, credential).status_code == 401


def test_manager_list_is_checked_at_every_sign_in(client, monkeypatch):
    monkeypatch.setattr(settings, "manager_emails", "boss@clinic.test, ANA@gmail.com")
    assert me(client, enter(client, note()))["role"] == "manager"
    monkeypatch.setattr(settings, "manager_emails", "")
    assert me(client, enter(client, note()))["role"] == "staff"


def test_only_an_address_google_runs_can_be_a_manager(client, monkeypatch):
    monkeypatch.setattr(settings, "manager_emails", "boss@clinic.test")
    assert me(client, enter(client, note(email="boss@clinic.test")))["role"] == "staff"
    workspace = note(email="boss@clinic.test", hd="clinic.test")
    assert me(client, enter(client, workspace))["role"] == "manager"


def test_too_many_tries_are_refused(client, monkeypatch):
    monkeypatch.setattr(settings, "google_per_window", 2)
    answers = [enter(client, "nonsense").status_code for _ in range(3)]
    assert answers == [401, 401, 429]


def test_deleting_an_account_does_not_reset_the_daily_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "daily_ai_questions", 1)

    def ask(question):
        headers = {"Authorization": f"Bearer {enter(client, note()).json()['access_token']}"}
        status = client.post("/api/ask", json={"question": question}, headers=headers).status_code
        client.delete("/api/me", headers=headers)
        return status

    assert ask("Where are the gloves kept today?") == 200
    assert ask("Where are the masks kept today?") == 429


def test_google_never_takes_over_a_password_login(client):
    assert enter(client, note(email="manager@example.com")).status_code == 409


def test_a_google_account_has_no_password(client):
    enter(client, note())
    form = {"username": "ana@gmail.com", "password": "x"}
    assert client.post("/api/login", data=form).status_code == 401


def test_off_without_a_client_id(client, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "")
    assert enter(client, note()).status_code == 404


def test_deleting_an_account_removes_its_questions(client, login):
    token = enter(client, note()).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/ask", json={"question": "How long do refills take?"}, headers=headers)
    boss = login("manager")
    assert len(client.get("/api/activity", headers=boss).json()) == 1
    assert client.delete("/api/me", headers=headers).status_code == 204
    assert client.get("/api/me", headers=headers).status_code == 401
    assert client.get("/api/activity", headers=boss).json() == []
    assert client.delete("/api/me", headers=boss).status_code == 403


def test_only_the_listed_site_may_call_from_a_browser(client):
    def allowed(origin):
        ask = {"Origin": origin, "Access-Control-Request-Method": "POST"}
        return client.options("/api/ask", headers=ask).headers.get("access-control-allow-origin")

    assert allowed("https://front.example") == "https://front.example"
    assert allowed("https://evil.example") is None
