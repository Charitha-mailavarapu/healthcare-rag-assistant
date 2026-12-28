"""Tables, plus the Postgres rules that decide who can read which document.

Reading documents always goes through reading_as(). It switches to a Postgres role that has
no rights except SELECT, and row level security hides restricted documents from that role.
A search that forgets to filter still can't return a page the person isn't allowed to see.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    text,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

from app.config import settings


class Role(StrEnum):
    STAFF = "staff"
    MANAGER = "manager"


class Audience(StrEnum):
    EVERYONE = "everyone"
    MANAGERS = "managers"


def now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True)}


class User(Base):
    __tablename__ = "users"

    # Random, never reused. If the database is rebuilt, an old token can't match a new person.
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20))
    # Google's permanent id for the person. Emails can change hands, this can't.
    google_id: Mapped[str | None] = mapped_column(String(255), unique=True)
    guest: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(default=now)


class Attempt(Base):
    """Sign-ins in progress or failed, and new guests. Only kept for a few minutes."""

    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(320), index=True)
    at: Mapped[datetime] = mapped_column(default=now)


class AiDay(Base):
    """AI questions per day. Kept apart from people, so deleting an account doesn't reset it."""

    __tablename__ = "ai_days"

    day: Mapped[date] = mapped_column(primary_key=True)
    used: Mapped[int]


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    filename: Mapped[str] = mapped_column(String(255))
    media_type: Mapped[str] = mapped_column(String(50))
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    audience: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="processing")
    problem: Mapped[str] = mapped_column(Text, default="")
    page_count: Mapped[int] = mapped_column(default=0)
    # The year on the document itself, not the day it was added here.
    published: Mapped[int | None]
    added_at: Mapped[datetime] = mapped_column(default=now)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)


class Page(Base):
    __tablename__ = "pages"
    __table_args__ = (UniqueConstraint("document_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    number: Mapped[int]
    text: Mapped[str] = mapped_column(Text)


class Passage(Base):
    """A slice of one page. It never crosses a page, so a citation has one exact page number."""

    __tablename__ = "passages"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    page: Mapped[int]
    start: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    words: Mapped[Any] = mapped_column(TSVECTOR)
    # Vectors from different models can't be compared, so each one remembers its model.
    embed_model: Mapped[str] = mapped_column(String(100))
    embedding: Mapped[Any] = mapped_column(Vector(settings.embed_size))


class QuestionLog(Base):
    __tablename__ = "question_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    asked_at: Mapped[datetime] = mapped_column(default=now, index=True)
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    claims: Mapped[int] = mapped_column(default=0)
    rejected: Mapped[int] = mapped_column(default=0)
    milliseconds: Mapped[int] = mapped_column(default=0)
    model: Mapped[str] = mapped_column(String(100))
    # True when a saved answer was shown, so the AI was not used.
    reused: Mapped[bool] = mapped_column(default=False)
    user: Mapped[User] = relationship()


READER = "rag_reader"

# Safe to run at every start.
ACCESS_RULES = f"""
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '{READER}') THEN
    CREATE ROLE {READER} NOLOGIN;
  END IF;
END $$;
GRANT {READER} TO CURRENT_USER;
GRANT SELECT ON documents, pages, passages TO {READER};

ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE passages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS read_documents ON documents;
CREATE POLICY read_documents ON documents FOR SELECT TO {READER} USING (
  audience = 'everyone' OR current_setting('app.role', true) = 'manager'
);
DROP POLICY IF EXISTS read_pages ON pages;
CREATE POLICY read_pages ON pages FOR SELECT TO {READER} USING (
  EXISTS (SELECT FROM documents d WHERE d.id = pages.document_id)
);
DROP POLICY IF EXISTS read_passages ON passages;
CREATE POLICY read_passages ON passages FOR SELECT TO {READER} USING (
  EXISTS (SELECT FROM documents d WHERE d.id = passages.document_id)
);
"""  # noqa: S608  READER is a constant above, never user input


def database_url() -> str:
    if settings.database_url:
        # Hosts hand out postgres:// or postgresql:// addresses. SQLAlchemy needs the driver name.
        _, _, rest = settings.database_url.partition("://")
        return f"postgresql+psycopg://{rest}"
    try:
        import pixeltable_pgserver
    except ImportError as error:
        raise RuntimeError(
            'Set DATABASE_URL, or run: pip install -e ".[local]" to use the built-in Postgres.'
        ) from error
    folder = settings.data_dir / "postgres"
    folder.mkdir(parents=True, exist_ok=True)
    uri: str = pixeltable_pgserver.get_server(folder).get_uri()  # type: ignore[attr-defined]
    return uri.replace("postgresql://", "postgresql+psycopg://", 1)


engine: Engine = create_engine(database_url(), pool_pre_ping=True)


def prepare_database() -> None:
    with engine.begin() as connection:
        # One start at a time, in case two copies of the app start together.
        connection.execute(text("SELECT pg_advisory_xact_lock(4711)"))
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(connection)
        # For databases made before Google sign-in was added.
        connection.execute(
            text("ALTER TABLE users ADD COLUMN IF NOT EXISTS google_id VARCHAR(255)")
        )
        connection.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS users_google_id_key ON users (google_id)")
        )
        connection.exec_driver_sql(ACCESS_RULES)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@contextmanager
def reading_as(role: Role) -> Iterator[Session]:
    """A read-only session that sees only what this role may see."""
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT set_config('app.role', :role, true)"), {"role": role.value})
        session.execute(text("SET TRANSACTION READ ONLY"))
        session.execute(text(f"SET LOCAL ROLE {READER}"))
        yield session
