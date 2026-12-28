import uuid
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, StringConstraints, computed_field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import Scope

from app import library
from app.ai import Embedder, Writer, get_embedder, get_writer
from app.answer import Outcome, Status, answer
from app.auth import (
    CurrentUser,
    Db,
    Editor,
    Manager,
    client_ip,
    create_token,
    google_user,
    new_guest,
    sign_in,
)
from app.config import settings, split
from app.db import (
    AiDay,
    Audience,
    Document,
    Page,
    QuestionLog,
    Role,
    now,
    prepare_database,
    reading_as,
)
from app.reading import UnreadableFile


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    prepare_database()
    library.fail_interrupted()
    yield


app = FastAPI(title="Healthcare RAG Assistant", lifespan=lifespan)
if settings.allowed_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=split(settings.allowed_origins),
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        max_age=600,
    )

EmbedderDep = Annotated[Embedder, Depends(get_embedder)]
WriterDep = Annotated[Writer, Depends(get_writer)]


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105


class SiteOut(BaseModel):
    guest_access: bool
    google_client_id: str


class GoogleIn(BaseModel):
    credential: Annotated[str, StringConstraints(max_length=5000)]


class GuestIn(BaseModel):
    role: Role


class Me(BaseModel):
    email: str
    guest: bool
    can_delete: bool
    role: Role
    demo: bool
    model: str


class AskIn(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class ClaimOut(Out):
    text: str
    quote: str
    document_id: uuid.UUID
    title: str
    published: int | None
    page: int
    start: int
    end: int

    @computed_field  # type: ignore[prop-decorator]
    @property
    def old(self) -> bool:
        """A warning is only honest when the year is known."""
        return self.published is not None and (
            now().year - self.published >= settings.old_after_years
        )


class AnswerOut(BaseModel):
    question: str
    status: Status
    message: str
    claims: list[ClaimOut]
    rejected: int
    milliseconds: int


class DocumentOut(Out):
    id: uuid.UUID
    title: str
    filename: str
    audience: Audience
    status: Literal["processing", "ready", "failed"]
    problem: str
    page_count: int
    published: int | None
    added_at: datetime


class PageOut(BaseModel):
    title: str
    number: int
    page_count: int
    text: str


class HistoryOut(Out):
    id: int
    asked_at: datetime
    question: str
    status: Status


class ActivityOut(HistoryOut):
    email: str
    claims: int
    rejected: int
    milliseconds: int
    model: str


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/login")
def login(
    request: Request, session: Db, form: Annotated[OAuth2PasswordRequestForm, Depends()]
) -> Token:
    user = sign_in(session, form.username, form.password, client_ip(request))
    return Token(access_token=create_token(user))


@app.get("/api/site")
def site() -> SiteOut:
    return SiteOut(guest_access=settings.guest_access, google_client_id=settings.google_client_id)


@app.post("/api/google")
def google(body: GoogleIn, request: Request, session: Db) -> Token:
    user = google_user(session, body.credential, client_ip(request))
    return Token(access_token=create_token(user))


@app.post("/api/guest")
def guest(body: GuestIn, request: Request, session: Db) -> Token:
    if not settings.guest_access:
        raise HTTPException(404, "Guest access is off.")
    return Token(access_token=create_token(new_guest(session, body.role, client_ip(request))))


@app.get("/api/me")
def me(user: CurrentUser, writer: WriterDep) -> Me:
    demo = writer.name == "demo"
    return Me(
        email=user.email,
        guest=user.guest,
        can_delete=not user.password_hash,
        role=Role(user.role),
        demo=demo,
        model=writer.name,
    )


@app.delete("/api/me", status_code=204)
def delete_account(session: Db, user: CurrentUser) -> None:
    """Removes the person and every question they asked."""
    if user.password_hash:
        raise HTTPException(403, "This login was set up by the site owner. Ask them to remove it.")
    session.delete(user)
    session.commit()


# Answers already worked out, so an example that everyone clicks costs one AI call and not fifty.
_answers: OrderedDict[tuple[str, ...], Outcome] = OrderedDict()
_ANSWERS_KEPT = 300


def _answer_key(session: Db, question: str, role: Role, writer: Writer) -> tuple[str, ...]:
    """Changes when a document is added, removed or finished, so an old answer is never reused.
    The role is part of it, so staff never get an answer worked out for a manager."""
    library_state = session.execute(
        select(func.count(Document.id), func.max(Document.added_at)).where(
            Document.status == "ready"
        )
    ).one()
    words = " ".join(question.lower().split())
    return (role.value, writer.name, words, *map(str, library_state))


@app.post("/api/ask")
def ask(
    body: AskIn, session: Db, user: CurrentUser, embedder: EmbedderDep, writer: WriterDep
) -> AnswerOut:
    user_id, role = user.id, Role(user.role)
    recent = session.scalar(
        select(func.count(QuestionLog.id)).where(
            QuestionLog.user_id == user_id, QuestionLog.asked_at > now() - timedelta(minutes=1)
        )
    )
    if (recent or 0) >= settings.questions_per_minute:
        raise HTTPException(429, "Too many questions in one minute. Wait a moment and try again.")
    key = _answer_key(session, body.question, role, writer)
    saved = _answers.get(key)
    if saved is None and settings.daily_ai_questions:
        # Counts and checks in one step, so questions sent at once can't slip past the limit.
        count = (
            insert(AiDay)
            .values(day=now().date(), used=1)
            .on_conflict_do_update(
                index_elements=[AiDay.day],
                set_={"used": AiDay.used + 1},
                where=AiDay.used < settings.daily_ai_questions,
            )
            .returning(AiDay.used)
        )
        allowed = session.scalar(count) is not None
        session.commit()
        if not allowed:
            raise HTTPException(
                429, "Today's free AI answers are used up. They come back at midnight UTC."
            )
    # Give the connection back while the AI works.
    session.close()

    outcome = saved or answer(body.question, role, embedder, writer, settings.passages_per_answer)
    if outcome.status != "failed":
        _answers[key] = outcome
        if len(_answers) > _ANSWERS_KEPT:
            _answers.popitem(last=False)
    session.add(
        QuestionLog(
            user_id=user_id,
            question=body.question,
            status=outcome.status,
            claims=len(outcome.claims),
            rejected=outcome.rejected,
            milliseconds=outcome.milliseconds,
            model=writer.name,
            reused=saved is not None,
        )
    )
    session.commit()
    return AnswerOut(
        question=body.question,
        status=outcome.status,
        message=outcome.message,
        claims=[ClaimOut.model_validate(claim) for claim in outcome.claims],
        rejected=outcome.rejected,
        milliseconds=outcome.milliseconds,
    )


@app.get("/api/history")
def history(session: Db, user: CurrentUser) -> list[HistoryOut]:
    query = (
        select(QuestionLog)
        .where(QuestionLog.user_id == user.id)
        .order_by(QuestionLog.id.desc())
        .limit(100)
    )
    return [HistoryOut.model_validate(item) for item in session.scalars(query)]


@app.get("/api/activity")
def activity(
    session: Db, user: Manager, limit: Annotated[int, Query(ge=1, le=200)] = 100
) -> list[ActivityOut]:
    query = select(QuestionLog).order_by(QuestionLog.id.desc()).limit(limit)
    if user.guest:
        # Strangers shouldn't read what other visitors typed.
        query = query.where(QuestionLog.user_id == user.id)
    return [
        ActivityOut(
            **HistoryOut.model_validate(item).model_dump(),
            email=item.user.email,
            claims=item.claims,
            rejected=item.rejected,
            milliseconds=item.milliseconds,
            model=item.model,
        )
        for item in session.scalars(query)
    ]


@app.get("/api/documents")
def documents(user: CurrentUser) -> list[DocumentOut]:
    with reading_as(Role(user.role)) as session:
        query = select(Document).order_by(Document.title)
        if user.role != Role.MANAGER:
            query = query.where(Document.status == "ready")
        return [DocumentOut.model_validate(item) for item in session.scalars(query)]


@app.post("/api/documents", status_code=202)
def add_document(
    session: Db,
    _editor: Editor,
    embedder: EmbedderDep,
    tasks: BackgroundTasks,
    file: UploadFile,
    title: Annotated[
        str, Form(), StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
    ],
    audience: Annotated[Audience, Form()],
    published: Annotated[int | None, Form(ge=1900, le=2100)] = None,
) -> dict[str, uuid.UUID]:
    limit = settings.max_upload_mb * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(413, f"Files can be up to {settings.max_upload_mb} MB.")
    try:
        document_id = library.register(
            session, content, file.filename or "file", title, audience, published
        )
    except UnreadableFile as error:
        raise HTTPException(422, str(error)) from error
    except library.AlreadyAdded as error:
        raise HTTPException(409, "This file is already in the library.") from error
    tasks.add_task(library.index, document_id, embedder)
    return {"id": document_id}


@app.delete("/api/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, session: Db, _editor: Editor) -> None:
    document = session.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "That document wasn't found.")
    session.delete(document)
    session.commit()


# A document you may not see gives the same reply as one that doesn't exist.


@app.get("/api/documents/{document_id}/pages/{number}")
def page(document_id: uuid.UUID, number: int, user: CurrentUser) -> PageOut:
    with reading_as(Role(user.role)) as session:
        row = session.execute(
            select(Document.title, Document.page_count, Page.text)
            .join(Page, Page.document_id == Document.id)
            .where(Document.id == document_id, Page.number == number)
        ).one_or_none()
    if row is None:
        raise HTTPException(404, "That page wasn't found.")
    return PageOut(title=row.title, number=number, page_count=row.page_count, text=row.text)


@app.get("/api/documents/{document_id}/file")
def original(document_id: uuid.UUID, user: CurrentUser) -> Response:
    with reading_as(Role(user.role)) as session:
        row = session.execute(
            select(Document.content, Document.media_type).where(Document.id == document_id)
        ).one_or_none()
    if row is None:
        raise HTTPException(404, "That document wasn't found.")
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"}
    return Response(row.content, media_type=row.media_type, headers=headers)


class Pages(StaticFiles):
    """Gives the app's own page for addresses like /documents, so a refresh works."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as error:
            if error.status_code != 404 or path.startswith(("api/", "assets/")):
                raise
            return await super().get_response("index.html", scope)


if settings.frontend_dir.is_dir():
    app.mount("/", Pages(directory=settings.frontend_dir, html=True))
