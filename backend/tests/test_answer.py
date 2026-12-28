import json
import uuid

import httpx
import pytest

from app.ai import (
    AiUnavailable,
    ApiEmbedder,
    ApiWriter,
    DemoEmbedder,
    DemoWriter,
    DraftClaim,
    Source,
    parse_claims,
)
from app.answer import answer, check, locate, numbers
from app.config import settings
from app.db import Role
from app.search import Found

TEXT = "Call everyone within 2 business days.\nTry 3 times on different days. Don\u2019t give up."
FOUND = [Found(1, uuid.uuid4(), "Calls", 2026, 4, 100, TEXT)]


class ScriptedWriter:
    name = "scripted"

    def __init__(self, *drafts):
        self.drafts = list(drafts)
        self.problems = []

    def draft(self, question, sources, problem):
        self.problems.append(problem)
        self.sources = sources
        return self.drafts.pop(0)


def test_a_true_quote_is_kept_and_located_on_its_page():
    draft = DraftClaim("Call within two business days.", 1, "call everyone within 2 business days")
    claims, problems = check([draft], FOUND)
    assert problems == []
    claim = claims[0]
    assert claim.page == 4
    assert claim.quote == "Call everyone within 2 business days"
    assert (claim.start, claim.end) == (100, 100 + len(claim.quote))


@pytest.mark.parametrize(
    ("claim", "source", "quote"),
    [
        ("Call within 5 days.", 1, "Call everyone within 2 business days"),
        ("Call soon.", 1, "Call everyone within 5 business days"),
        ("Call soon.", 1, "Call everyone on different days"),
        ("Call soon.", 2, "Call everyone within 2 business days"),
        ("Call soon.", 0, "Call everyone within 2 business days"),
        ("Call soon.", 1, "business days"),
        ("Call soon.", 1, ""),
        ("", 1, "Call everyone within 2 business days"),
        ("Call soon.", 1, "all everyone within 2 business"),
    ],
)
def test_invented_or_stretched_claims_are_dropped(claim, source, quote):
    claims, problems = check([DraftClaim(claim, source, quote)], FOUND)
    assert claims == []
    assert len(problems) == 1


@pytest.mark.parametrize(
    "quote",
    [
        "days. Try 3 times",
        '"Try 3 times on different days."',
        "Don't give up",
        "TRY  3   TIMES",
    ],
)
def test_harmless_differences_are_forgiven(quote):
    assert locate(quote, TEXT) is not None


def test_only_the_spaces_around_a_slash_are_forgiven():
    page = "Repeat it anytime policies are updated/ revised. Use a refrigerator/freezer unit."
    for quote in (
        "anytime policies are updated/revised",
        "anytime policies are updated / revised",
        "anytime policies are updated/ revised",
        "Use a refrigerator / freezer unit",
    ):
        place = locate(quote, page)
        assert place is not None, quote
        assert page[place[0] : place[1]].replace(" ", "") == quote.replace(" ", "")
    for quote in (
        "anytime policies are updated revised",
        "anytime policies are updatedrevised",
        "anytime policies are updated/removed",
        "anytime policies are updated/revise",
    ):
        assert locate(quote, page) is None, quote


def test_quotes_are_matched_as_plain_text_not_patterns():
    assert locate(".* .* .*", TEXT) is None
    assert locate("cost (each) is $5", "The cost (each) is $5 today") is not None


def test_numbers_match_as_words_or_digits():
    assert numbers("Two of 1,500 at 7:30") == {"2", "1500", "7:30"}


def test_one_bad_draft_gets_one_more_try_with_the_reason():
    bad = DraftClaim("Refills take 9 days.", 1, "refills take up to 9 business days")
    good = DraftClaim(
        "Refills take up to 3 business days.", 1, "refills take up to 3 business days"
    )
    writer = ScriptedWriter([bad], [good])
    outcome = answer("How long do refills take?", Role.STAFF, DemoEmbedder(), writer, 5)
    assert (outcome.status, outcome.rejected) == ("answered", 1)
    assert outcome.claims[0].title == "Prescription Refill Requests"
    assert "not in source 1" in writer.problems[1]


def test_unproven_answers_are_never_shown():
    bad = DraftClaim("Refills are instant.", 1, "refills are always instant here")
    writer = ScriptedWriter([bad], [bad])
    outcome = answer("How long do refills take?", Role.STAFF, DemoEmbedder(), writer, 5)
    assert (outcome.status, outcome.claims, outcome.rejected) == ("no_answer", [], 2)


def reply(content):
    body = {"choices": [{"message": {"content": content}}]}
    return httpx.MockTransport(lambda request: httpx.Response(200, json=body))


def test_api_writer_sends_sources_and_reads_the_reply():
    sent = []

    def handler(request):
        sent.append((str(request.url), json.loads(request.content)))
        content = '```json\n{"claims": [{"text": "T", "source": "1", "quote": "Q"}]}\n```'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    config = settings.model_copy(update={"llm_model": "m", "llm_base_url": "http://ai.test/v1"})
    writer = ApiWriter(config, httpx.MockTransport(handler))
    drafts = writer.draft("Why?", [Source(1, "Calls", 4, TEXT)], "")
    assert drafts == [DraftClaim("T", 1, "Q")]
    url, body = sent[0]
    assert url == "http://ai.test/v1/chat/completions"
    assert "[Source 1] Calls, page 4" in body["messages"][1]["content"]


@pytest.mark.parametrize("text", ["no json", "{broken", '{"answer": 1}', '{"claims": "x"}', None])
def test_unreadable_replies_are_caught(text):
    with pytest.raises(AiUnavailable):
        parse_claims(text)


def test_malformed_claims_are_skipped():
    text = '{"claims": [1, {"text": "a"}, {"text": "a", "source": 1, "quote": "b"}]}'
    assert parse_claims(text) == [DraftClaim("a", 1, "b")]


def test_outage_becomes_a_message():
    writer = ApiWriter(settings, httpx.MockTransport(lambda request: httpx.Response(500)))
    outcome = answer("How long do refills take?", Role.STAFF, DemoEmbedder(), writer, 5)
    assert outcome.status == "failed"
    assert outcome.message == "The answer model returned an error."


def embedder(size, handler=None):
    def default(request):
        count = len(json.loads(request.content)["input"])
        # Sent in reverse on purpose. The order must come from "index".
        data = [{"index": i, "embedding": [float(i)] * size} for i in reversed(range(count))]
        return httpx.Response(200, json={"data": data})

    config = settings.model_copy(update={"embed_model": "e", "embed_size": 4})
    return ApiEmbedder(config, httpx.MockTransport(handler or default))


def test_api_embedder_keeps_order_across_batches():
    vectors = embedder(4).documents([str(n) for n in range(40)])
    assert len(vectors) == 40
    assert vectors[1][0] == 1
    assert vectors[33][0] == 1


def test_wrong_vector_size_is_explained():
    with pytest.raises(AiUnavailable, match="EMBED_SIZE is 4"):
        embedder(3).question("Hi")


def test_demo_writer_refuses_when_words_do_not_match():
    sources = [Source(1, "Calls", 4, TEXT)]
    assert DemoWriter().draft("Which insurance plans are accepted?", sources, "") == []
    assert "3 times" in DemoWriter().draft("How many times do we try?", sources, "")[0].text


def test_thinking_models_get_their_settings_and_unpacked_json_is_read():
    sent = []

    def handler(request):
        sent.append(json.loads(request.content))
        content = {"claims": [{"text": "T", "source": 1, "quote": "Q"}]}
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    changes = {"llm_max_tokens": 2500, "llm_reasoning_effort": "low", "llm_json_mode": False}
    writer = ApiWriter(settings.model_copy(update=changes), httpx.MockTransport(handler))
    assert writer.draft("Why?", [], "") == [DraftClaim("T", 1, "Q")]
    assert sent[0]["max_tokens"] == 2500
    assert sent[0]["reasoning_effort"] == "low"
    assert "response_format" not in sent[0]
