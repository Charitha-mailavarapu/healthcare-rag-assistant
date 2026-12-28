"""Who can see what. Postgres itself has to refuse, so most of these skip the app's own code."""

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.ai import DemoEmbedder
from app.db import Document, Page, Passage, Role, reading_as
from app.search import Mode, search

SECRET = "Billing Adjustments"


def test_postgres_hides_restricted_rows_even_from_a_plain_select():
    with reading_as(Role.STAFF) as session:
        titles = set(session.scalars(select(Document.title)))
        staff_counts = [session.scalar(select(func.count(t.id))) for t in (Page, Passage)]
    with reading_as(Role.MANAGER) as session:
        all_titles = set(session.scalars(select(Document.title)))
        all_counts = [session.scalar(select(func.count(t.id))) for t in (Page, Passage)]
    assert SECRET not in titles
    assert all_titles - titles == {SECRET}
    assert all(
        0 < staff < everyone for staff, everyone in zip(staff_counts, all_counts, strict=True)
    )


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM users",
        "SELECT * FROM question_log",
        "DELETE FROM documents",
        "UPDATE documents SET audience = 'everyone'",
    ],
)
def test_the_reader_can_do_nothing_but_read_documents(sql):
    with pytest.raises(DBAPIError), reading_as(Role.MANAGER) as session:
        session.execute(text(sql))


def test_the_role_does_not_leak_into_the_next_session():
    with reading_as(Role.MANAGER):
        pass
    with reading_as(Role.STAFF) as session:
        assert SECRET not in set(session.scalars(select(Document.title)))


@pytest.mark.parametrize("mode", Mode)
def test_every_kind_of_search_respects_access(mode):
    question = "How much can the practice manager write off?"
    staff = search(question, Role.STAFF, DemoEmbedder(), 20, mode)
    boss = search(question, Role.MANAGER, DemoEmbedder(), 20, mode)
    assert SECRET not in {f.title for f in staff}
    assert SECRET in {f.title for f in boss}


def test_restricted_document_looks_like_a_missing_one(client, login, document_id):
    secret = document_id(SECRET)
    missing = "00000000-0000-4000-8000-000000000000"
    for path in ("pages/1", "file"):
        hidden = client.get(f"/api/documents/{secret}/{path}", headers=login("staff"))
        absent = client.get(f"/api/documents/{missing}/{path}", headers=login("staff"))
        assert hidden.status_code == absent.status_code == 404
        assert hidden.json() == absent.json()
        assert client.get(f"/api/documents/{secret}/{path}", headers=login("manager")).is_success


def test_staff_cannot_get_a_restricted_answer(client, login):
    question = {"question": "How much can the practice manager approve?"}
    staff = client.post("/api/ask", json=question, headers=login("staff")).json()
    boss = client.post("/api/ask", json=question, headers=login("manager")).json()
    assert SECRET not in str(staff)
    assert "500 dollars" in boss["claims"][0]["text"]


def test_staff_cannot_change_the_library_or_see_activity(client, login, document_id):
    headers = login("staff")
    files = {"file": ("a.txt", b"Hello there.")}
    form = {"title": "A", "audience": "everyone"}
    assert client.post("/api/documents", files=files, data=form, headers=headers).status_code == 403
    path = f"/api/documents/{document_id('Vaccine Fridge Procedure')}"
    assert client.delete(path, headers=headers).status_code == 403
    assert client.get("/api/activity", headers=headers).status_code == 403
    assert client.get("/api/documents").status_code == 401


def test_a_rare_word_beats_a_common_one():
    found = search("vaccine generator", Role.STAFF, DemoEmbedder(), 1, Mode.WORDS)
    assert "generator" in found[0].text


def test_a_question_of_only_common_words_finds_nothing():
    assert search("what is it and who are they", Role.STAFF, DemoEmbedder(), 5, Mode.WORDS) == []
