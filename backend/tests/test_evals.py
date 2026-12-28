"""Checks the test questions themselves, so a wrong answer key can't hide."""

import uuid

import pytest
from sqlalchemy import select

from app.answer import Claim, Outcome
from app.db import Document, Page, Role, reading_as
from evals.run import grade, load, mentions

SETS = {name: load(name) for name in ("clinic", "public", "holdout")}
CASES = [case for cases in SETS.values() for case in cases]


def test_sizes_and_no_repeats():
    assert {name: len(cases) for name, cases in SETS.items()} == {
        "clinic": 30,
        "public": 30,
        "holdout": 24,
    }
    asked = [case["q"].lower() for case in CASES]
    assert len(set(asked)) == len(asked)


@pytest.fixture(scope="module")
def pages():
    with reading_as(Role.MANAGER) as session:
        rows = session.execute(
            select(Document.title, Page.number, Page.text).join(
                Page, Page.document_id == Document.id
            )
        )
        return {(title, number): text for title, number, text in rows}


# These keys accept an answer in other words than the page uses, so only the page is checked.
OWN_WORDS = {
    "Can we send a job applicant's physical results to the employer without asking the patient?",
}


@pytest.mark.parametrize("case", CASES, ids=lambda case: case["q"])
def test_every_listed_page_holds_the_facts(case, pages):
    if not case["where"]:
        assert case["facts"] == []
        return
    assert case["facts"]
    for place in case["where"]:
        assert place in pages
        if case["q"] not in OWN_WORDS:
            for group in case["facts"]:
                assert any(mentions(pages[place], option) for option in group), (place, group)


def test_grading():
    case = {"q": "", "where": [("Calls", 2), ("Phones", 9)], "facts": [["5 days", "five days"]]}
    unknown = {"q": "", "where": [], "facts": []}

    def said(text, page=2, title="Calls"):
        claim = Claim(text, "", uuid.uuid4(), title, None, page, 0, 0)
        return Outcome("answered", claims=[claim])

    assert grade(case, said("Within five days.")) == "correct"
    assert grade(case, said("Within 5 days.", 9, "Phones")) == "correct"
    assert grade(case, said("Within 5 days.", 9)) == "wrong"
    assert grade(case, said("Within 15 days.")) == "wrong"
    assert grade(case, Outcome("no_answer")) == "no answer"
    assert grade(unknown, Outcome("no_answer")) == "correct"
    assert grade(unknown, said("Anything")) == "wrong"
    assert not mentions("Do it now", "no")


def test_cannot_and_short_forms_count_as_not():
    for text in ("Staff cannot approve it", "You can't", "You can\u2019t", "They DON'T do this"):
        assert mentions(text, "not"), text
    for text in ("Staff can approve it", "It is important", "Wait for the tent", "Note this"):
        assert not mentions(text, "not"), text
    # Only "not" is widened. Other key words still need an exact match.
    assert not mentions("You cannot", "never")
    assert not mentions("You can't", "no")
