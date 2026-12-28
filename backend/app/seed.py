"""Creates two logins and adds the sample documents. Run: python -m app.seed"""

import json
import os
import secrets
from collections.abc import Iterable
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import library
from app.ai import get_embedder
from app.auth import passwords
from app.config import BACKEND_DIR, settings
from app.db import Audience, Document, Role, User, engine, prepare_database

SAMPLES = BACKEND_DIR / "samples"


def add_users(password: str, roles: Iterable[Role] = Role) -> list[str]:
    created = []
    with Session(engine) as session:
        for role in roles:
            email = f"{role}@example.com"
            if session.scalar(select(User).where(User.email == email)) is None:
                hashed = passwords.hash(password)
                session.add(User(email=email, password_hash=hashed, role=role.value))
                created.append(email)
        session.commit()
    return created


def add_samples() -> None:
    embedder = get_embedder()
    for item in json.loads((SAMPLES / "samples.json").read_text()):
        with Session(engine) as session:
            content = (SAMPLES / item["file"]).read_bytes()
            audience = Audience(item["audience"])
            try:
                new = library.register(
                    session,
                    content,
                    Path(item["file"]).name,
                    item["title"],
                    audience,
                    item["published"],
                )
            except library.AlreadyAdded:
                continue
        library.index(new, embedder)
    for document_id in library.needs_reindex(embedder):
        library.index(document_id, embedder)
    with Session(engine) as session:
        for title, status, problem in session.execute(
            select(Document.title, Document.status, Document.problem).order_by(Document.title)
        ):
            print(f"  {status:10} {title} {problem}")


def main() -> None:
    prepare_database()
    chosen = os.environ.get("DEMO_PASSWORD")
    password = chosen or secrets.token_urlsafe(9)
    # On a public site visitors use guest accounts, so the only login is the owner's.
    roles = [Role.MANAGER] if settings.guest_access else list(Role)
    if settings.guest_access and not chosen:
        roles = []
    created = add_users(password, roles)
    print(f"Documents (search model: {get_embedder().name}):")
    add_samples()
    if created:
        print("Logins created:", ", ".join(created))
        print("Password:", "the DEMO_PASSWORD you set" if chosen else password)
    elif roles:
        print("Logins already exist, so their passwords were not changed.")


if __name__ == "__main__":
    main()
