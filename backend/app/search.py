"""Finds passages by exact words, by meaning, or both."""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from enum import StrEnum

from sqlalchemy import Select, select, text
from sqlalchemy.orm import Session

from app.ai import Embedder
from app.db import Document, Passage, Role, reading_as

CANDIDATES = 20
# From the paper that introduced reciprocal rank fusion. It softens the lead of first place.
RRF = 60


class Mode(StrEnum):
    WORDS = "words"
    MEANING = "meaning"
    BOTH = "both"


@dataclass(frozen=True)
class Found:
    passage_id: int
    document_id: uuid.UUID
    title: str
    published: int | None
    page: int
    start: int
    text: str


def search(
    question: str, role: Role, embedder: Embedder, limit: int, mode: Mode = Mode.BOTH
) -> list[Found]:
    # Ask the model first, so a slow model doesn't hold a database connection.
    vector = embedder.question(question) if mode != Mode.WORDS else None
    with reading_as(role) as session:
        rankings = []
        if mode != Mode.MEANING:
            rankings.append(_by_words(session, question))
        if vector is not None:
            rankings.append(_by_meaning(session, vector, embedder.name))
        ids = _merge(rankings)[:limit]
        rows = session.execute(
            select(Passage, Document.title, Document.published)
            .join(Document, Document.id == Passage.document_id)
            .where(Passage.id.in_(ids))
        ).all()
        found = {
            p.id: Found(p.id, p.document_id, title, published, p.page, p.start, p.text)
            for p, title, published in rows
        }
    return [found[i] for i in ids]


def _ready() -> Select[int]:
    return (
        select(Passage.id)
        .join(Document, Document.id == Passage.document_id)
        .where(Document.status == "ready")
        .limit(CANDIDATES)
    )


# BM25: a word counts more when few passages have it, and less each time it repeats. Postgres's own
# ranking has no idea that "generator" is rarer than "vaccine". The counts only cover passages this
# role can see, so scores give no hint about hidden documents.
BM25 = text("""
WITH visible AS (
  SELECT p.id, p.words, length(p.words) AS size
  FROM passages p JOIN documents d ON d.id = p.document_id
  WHERE d.status = 'ready'
), totals AS (
  SELECT count(*) AS passages, avg(size) AS usual_size FROM visible
), hits AS (
  SELECT v.id, v.size, w.lexeme, cardinality(w.positions) AS times
  FROM visible v, unnest(v.words) AS w
  WHERE w.lexeme = ANY(tsvector_to_array(to_tsvector('english', :question)))
), rarity AS (
  SELECT lexeme, ln(1 + (max(passages) - count(*) + 0.5) / (count(*) + 0.5)) AS weight
  FROM hits, totals GROUP BY lexeme
)
SELECT h.id
FROM hits h JOIN rarity USING (lexeme), totals
GROUP BY h.id
ORDER BY sum(weight * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * h.size / usual_size))) DESC, h.id
LIMIT :candidates
""")


def _by_words(session: Session, question: str) -> list[int]:
    return list(session.scalars(BM25, {"question": question, "candidates": CANDIDATES}))


def _by_meaning(session: Session, vector: list[float], model: str) -> list[int]:
    # Compares against every passage. That is exact, and quick enough for a clinic's documents.
    distance = Passage.embedding.cosine_distance(vector)
    query = _ready().where(Passage.embed_model == model).order_by(distance, Passage.id)
    return list(session.scalars(query))


def _merge(rankings: list[list[int]]) -> list[int]:
    """Reciprocal rank fusion: only positions count, so the two kinds of score never mix."""
    scores: dict[int, float] = defaultdict(float)
    for ranking in rankings:
        for position, passage_id in enumerate(ranking, start=1):
            scores[passage_id] += 1 / (RRF + position)
    return sorted(scores, key=lambda i: (-scores[i], i))
