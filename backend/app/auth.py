import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from jwt import PyJWKClient
from pwdlib import PasswordHash
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings, split
from app.db import Attempt, Role, User, get_session, now

ALGORITHM = "HS256"
passwords = PasswordHash.recommended()
# Checked when the email is unknown, so both cases take about the same time.
_DUMMY_HASH = passwords.hash("not a real password")
_bearer = OAuth2PasswordBearer(tokenUrl="/api/login")

Db = Annotated[Session, Depends(get_session)]


def _take_turn(session: Session, key: str, allowed: int) -> None:
    """Counts and saves under one lock. Otherwise many requests sent at once all pass the count."""
    since = now() - timedelta(minutes=settings.login_window_minutes)
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": key})
    session.execute(delete(Attempt).where(Attempt.at < since))
    used = session.scalar(select(func.count(Attempt.id)).where(Attempt.key == key)) or 0
    if used < allowed:
        session.add(Attempt(key=key))
    session.commit()
    if used >= allowed:
        raise HTTPException(
            429, f"Too many attempts. Try again in {settings.login_window_minutes} minutes."
        )


def sign_in(session: Session, email: str, password: str, ip: str) -> User:
    email = email.strip().lower()
    if len(email) > 255:
        raise HTTPException(401, "That email and password don't match.")
    key = f"{email}|{ip}"
    _take_turn(session, key, settings.login_failures_allowed)
    # Guests and Google users have no password, so they can never sign in this way.
    user = session.scalar(select(User).where(User.email == email, User.password_hash != ""))
    correct = passwords.verify(password, user.password_hash if user else _DUMMY_HASH)
    if user is None or not correct:
        raise HTTPException(401, "That email and password don't match.")
    session.execute(delete(Attempt).where(Attempt.key == key))
    session.commit()
    return user


def new_guest(session: Session, role: Role, ip: str) -> User:
    """Each visitor gets an account, so nobody sees another visitor's questions."""
    _take_turn(session, f"guest|{ip}", settings.guests_per_window)
    session.execute(delete(User).where(User.guest, User.created_at < now() - timedelta(days=2)))
    name = f"guest-{uuid.uuid4().hex[:12]}@guest.invalid"
    user = User(email=name, password_hash="", role=role.value, guest=True)
    session.add(user)
    session.commit()
    return user


@lru_cache
def _google_keys(url: str) -> PyJWKClient:
    return PyJWKClient(url, timeout=10)


def google_user(session: Session, credential: str, ip: str) -> User:
    """Google signs a short note saying who the person is. This checks the signature, that the
    note was written for this app, that it is recent, and that Google confirmed the email."""
    if not settings.google_client_id:
        raise HTTPException(404, "Google sign-in is off.")
    _take_turn(session, f"google|{ip}", settings.google_per_window)
    try:
        key = _google_keys(settings.google_certs_url).get_signing_key_from_jwt(credential)
        claims = jwt.decode(
            credential,
            key.key,
            algorithms=["RS256"],
            audience=settings.google_client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            options={"require": ["exp", "iat", "aud", "iss", "sub"]},
            leeway=30,
        )
    except jwt.PyJWKClientConnectionError as error:
        raise HTTPException(503, "Google can't be reached right now. Try again.") from error
    except jwt.PyJWTError as error:
        raise HTTPException(401, "Google sign-in didn't work. Try again.") from error
    email = str(claims.get("email", "")).strip().lower()
    if not email or len(email) > 255 or claims.get("email_verified") is not True:
        raise HTTPException(401, "Google hasn't confirmed this email address.")

    managers = {address.lower() for address in split(settings.manager_emails)}
    # Google only vouches for who owns the address when it runs the mailbox: Gmail or Workspace.
    sure = email.endswith("@gmail.com") or bool(claims.get("hd"))
    role = Role.MANAGER if sure and email in managers else Role.STAFF
    user = session.scalar(select(User).where(User.google_id == claims["sub"]))
    if user is None:
        user = User(google_id=claims["sub"], password_hash="")
        session.add(user)
    # Set at every sign-in, so removing someone from the manager list takes effect.
    user.email, user.role = email, role.value
    try:
        session.commit()
    except IntegrityError as error:
        # Never joined automatically. Whoever has the password may not be the same person.
        raise HTTPException(409, "This email already has another way to sign in.") from error
    return user


def client_ip(request: Request) -> str:
    if settings.client_ip_header:
        return request.headers.get(settings.client_ip_header, "")[:64]
    return request.client.host if request.client else ""


def create_token(user: User) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=settings.token_minutes)
    return jwt.encode({"sub": str(user.id), "exp": expires}, settings.secret_key, ALGORITHM)


def current_user(session: Db, token: Annotated[str, Depends(_bearer)]) -> User:
    user = None
    try:
        claims = jwt.decode(
            token, settings.secret_key, algorithms=[ALGORITHM], options={"require": ["exp", "sub"]}
        )
        user = session.get(User, uuid.UUID(claims["sub"]))
    except (jwt.InvalidTokenError, ValueError):
        pass
    if user is None:
        raise HTTPException(401, "Sign in again.", headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def manager(user: CurrentUser) -> User:
    if user.role != Role.MANAGER:
        raise HTTPException(403, "Only managers can do this.")
    return user


def editor(user: Annotated[User, Depends(manager)]) -> User:
    if user.guest:
        raise HTTPException(403, "Guests can look around, but can't change the library.")
    return user


Manager = Annotated[User, Depends(manager)]
Editor = Annotated[User, Depends(editor)]
