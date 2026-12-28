"""Adds files to the library."""

import hashlib
import logging
import uuid

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.ai import AiUnavailable, Embedder
from app.config import settings
from app.db import Audience, Document, Page, Passage, engine
from app.reading import UnreadableFile, cut, media_type, read_pages

log = logging.getLogger(__name__)


class AlreadyAdded(Exception):
    pass


def register(
    session: Session,
    content: bytes,
    filename: str,
    title: str,
    audience: Audience,
    published: int | None,
) -> uuid.UUID:
    """Saves the file. index() then does the slow part."""
    kind = media_type(content)
    digest = hashlib.sha256(content).hexdigest()
    if session.scalar(select(Document.id).where(Document.sha256 == digest)):
        raise AlreadyAdded
    document = Document(
        title=title,
        filename=filename[:255],
        media_type=kind,
        sha256=digest,
        audience=audience.value,
        published=published,
        content=content,
    )
    session.add(document)
    session.commit()
    return document.id


def index(document_id: uuid.UUID, embedder: Embedder) -> None:
    """Reads, cuts and embeds a file. Its passages appear all at once, or not at all."""
    problem = ""
    try:
        _index(document_id, embedder)
    except (UnreadableFile, AiUnavailable) as error:
        problem = str(error)
    except Exception:
        log.exception("Could not index document %s", document_id)
        problem = "Something went wrong while reading this file. Delete it and try again."
    if problem:
        with Session(engine) as session:
            session.execute(
                update(Document)
                .where(Document.id == document_id)
                .values(status="failed", problem=problem)
            )
            session.commit()


def _index(document_id: uuid.UUID, embedder: Embedder) -> None:
    with Session(engine) as session:
        document = session.get(Document, document_id)
        if document is None:
            return
        content, title = document.content, document.title
    pages = read_pages(content, settings.max_pages)
    slices = [
        (number, s)
        for number, page in enumerate(pages, start=1)
        for s in cut(page, settings.passage_size)
    ]
    # The title helps a passage that says "call within 2 days" without naming the topic.
    vectors = embedder.documents([f"{title}\n{s.text}" for _, s in slices])
    with Session(engine) as session, session.begin():
        # Locks the row, so a delete at the same moment waits or wins cleanly.
        row = session.get(Document, document_id, with_for_update=True)
        if row is None:
            return
        session.execute(delete(Page).where(Page.document_id == document_id))
        session.execute(delete(Passage).where(Passage.document_id == document_id))
        session.add_all(
            Page(document_id=document_id, number=n, text=page)
            for n, page in enumerate(pages, start=1)
        )
        session.add_all(
            Passage(
                document_id=document_id,
                page=number,
                start=s.start,
                text=s.text,
                words=func.to_tsvector("english", f"{title}\n{s.text}"),
                embed_model=embedder.name,
                embedding=vector,
            )
            for (number, s), vector in zip(slices, vectors, strict=True)
        )
        row.status, row.problem, row.page_count = "ready", "", len(pages)


def fail_interrupted() -> None:
    """Indexing runs inside the app, so a restart stops it. Say so instead of waiting forever."""
    with Session(engine) as session:
        session.execute(
            update(Document)
            .where(Document.status == "processing")
            .values(
                status="failed", problem="The server restarted. Delete this file and add it again."
            )
        )
        session.commit()


def needs_reindex(embedder: Embedder) -> list[uuid.UUID]:
    """Documents that failed before, or whose vectors came from another model."""
    other_model = select(Passage.document_id).where(Passage.embed_model != embedder.name)
    query = select(Document.id).where(
        or_(Document.status == "failed", Document.id.in_(other_model))
    )
    with Session(engine) as session:
        return list(session.scalars(query))
