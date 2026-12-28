import secrets
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # A random secret means everyone is signed out on restart. Set one when you deploy.
    secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32), min_length=32)
    token_minutes: int = 480
    login_failures_allowed: int = 5
    login_window_minutes: int = 15

    # Empty means: run a private Postgres inside backend/data (needs the "local" extra).
    database_url: str = ""
    data_dir: Path = BACKEND_DIR / "data"
    frontend_dir: Path = BACKEND_DIR.parent / "frontend" / "dist"

    # Any server that speaks the OpenAI format. Empty model names mean demo mode, with no AI.
    llm_base_url: str = "http://localhost:11434/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    embed_base_url: str = "http://localhost:11434/v1"
    embed_api_key: str = ""
    embed_model: str = ""
    # Must match the embedding model. nomic-embed-text gives 768 numbers.
    embed_size: int = 768
    ai_timeout_seconds: float = 90
    # Models that think before they answer need room for the thinking too. Try 2500 for those.
    llm_max_tokens: int = 700
    # "low", "medium" or "high" for thinking models. Leave empty for the rest, or they may refuse.
    llm_reasoning_effort: str = ""
    # Asks the server to force valid JSON. Turn off if a model rejects it.
    llm_json_mode: bool = True

    # From Google Cloud. Not a secret. Empty turns "Sign in with Google" off.
    google_client_id: str = ""
    google_certs_url: str = "https://www.googleapis.com/oauth2/v3/certs"
    google_per_window: int = 20
    # Google accounts that get manager rights, separated by commas. Everyone else is staff.
    # Only Gmail and Google Workspace addresses work here.
    manager_emails: str = ""
    # Web addresses that may call this API, separated by commas. Needed when the front end is
    # hosted somewhere else, for example https://my-app.vercel.app
    allowed_origins: str = ""

    # For a public site: anyone can look around without a password, but can't change anything.
    guest_access: bool = False
    guests_per_window: int = 10
    # Questions a day that may use the AI, for the whole site. 0 means no limit.
    daily_ai_questions: int = 0
    # The header your host sets to the visitor's address, for example CF-Connecting-IP.
    # Only name a header the host always overwrites. Otherwise visitors can fake it.
    client_ip_header: str = ""

    max_upload_mb: int = 10
    max_pages: int = 200
    passages_per_answer: int = 5
    # Letters per passage. After changing it, run "python -m app.seed" on an empty database.
    passage_size: int = 700
    # Older documents get a warning, because health rules change.
    old_after_years: int = 5
    questions_per_minute: int = 10


def split(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


settings = Settings()
