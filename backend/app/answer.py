"""Question -> passages -> draft -> check -> answer.

The AI's draft is never shown as it is. Plain code checks each claim: the quote must really be
in the cited passage, and every number in the claim must be in the quote.
"""

import re
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from app.ai import AiUnavailable, DraftClaim, Embedder, Source, Writer
from app.db import Role
from app.search import Found, search

Status = Literal["answered", "no_answer", "failed"]
ATTEMPTS = 2
NOT_FOUND = "The documents you can see don't answer this."

NUMBER_WORDS = {
    word: str(value)
    for value, word in enumerate(
        "zero one two three four five six seven eight nine ten eleven twelve".split()
    )
} | {"fifteen": "15", "twenty": "20", "thirty": "30", "sixty": "60", "ninety": "90"}


@dataclass(frozen=True)
class Claim:
    text: str
    quote: str
    document_id: uuid.UUID
    title: str
    published: int | None
    page: int
    # Where the quote sits in the page's text, for highlighting.
    start: int
    end: int


@dataclass(frozen=True)
class Outcome:
    status: Status
    message: str = ""
    claims: list[Claim] = field(default_factory=list)
    rejected: int = 0
    milliseconds: int = 0


def answer(question: str, role: Role, embedder: Embedder, writer: Writer, limit: int) -> Outcome:
    started = time.monotonic()
    rejected = 0

    def finish(status: Status, message: str = "", claims: list[Claim] | None = None) -> Outcome:
        elapsed = round((time.monotonic() - started) * 1000)
        return Outcome(status, message, claims or [], rejected, elapsed)

    try:
        found = search(question, role, embedder, limit)
        if not found:
            return finish("no_answer", NOT_FOUND)
        sources = [Source(n, f.title, f.page, f.text) for n, f in enumerate(found, start=1)]
        problem = ""
        for _ in range(ATTEMPTS):
            drafts = writer.draft(question, sources, problem)
            if not drafts:
                return finish("no_answer", NOT_FOUND)
            claims, problems = check(drafts, found)
            rejected += len(problems)
            if claims:
                return finish("answered", claims=claims)
            problem = problems[0]
    except AiUnavailable as error:
        return finish("failed", str(error))
    return finish("no_answer", "An answer was drafted, but its quotes don't match the documents.")


def check(drafts: Sequence[DraftClaim], found: Sequence[Found]) -> tuple[list[Claim], list[str]]:
    claims: list[Claim] = []
    problems: list[str] = []
    for draft in drafts:
        if not 1 <= draft.source <= len(found):
            problems.append(f"There is no source {draft.source}.")
            continue
        passage = found[draft.source - 1]
        place = locate(draft.quote, passage.text)
        if place is None:
            problems.append(f"The quote is not in source {draft.source}.")
            continue
        quote = passage.text[place[0] : place[1]]
        extra = numbers(draft.text) - numbers(quote)
        if extra:
            problems.append(f"The quote doesn't contain {', '.join(sorted(extra))}.")
            continue
        if not draft.text:
            problems.append("A claim was empty.")
            continue
        claims.append(
            Claim(
                draft.text,
                quote,
                passage.document_id,
                passage.title,
                passage.published,
                passage.page,
                passage.start + place[0],
                passage.start + place[1],
            )
        )
    return claims, problems


_DASHES = "[-\u2010-\u2015]"
_SINGLE = "['\u2018\u2019]"
_DOUBLE = '["\u201c\u201d]'


def locate(quote: str, passage: str) -> tuple[int, int] | None:
    """Finds the quote, forgiving only line breaks, capitals, spaces around "/" and the style of
    quotes or dashes. Every letter must match."""
    words = re.sub(r"\s*/\s*", "/", quote).strip().strip("\"'\u201c\u201d\u2018\u2019. ").split()
    if len(words) < 3:
        return None
    pattern = r"\s+".join(_flexible(word) for word in words)
    match = re.search(rf"(?<!\w){pattern}(?!\w)", passage, re.IGNORECASE)
    return match.span() if match else None


def _flexible(word: str) -> str:
    out = ""
    for character in word:
        if re.fullmatch(_DASHES, character):
            out += _DASHES
        elif re.fullmatch(_SINGLE, character):
            out += _SINGLE
        elif re.fullmatch(_DOUBLE, character):
            out += _DOUBLE
        elif character == "/":
            out += r"\s*/\s*"
        else:
            out += re.escape(character)
    return out


def numbers(text: str) -> set[str]:
    lowered = text.lower()
    digits = {n.replace(",", "") for n in re.findall(r"\d+(?:[.,:]\d+)*", lowered)}
    return digits | {NUMBER_WORDS[w] for w in re.findall(r"[a-z]+", lowered) if w in NUMBER_WORDS}
