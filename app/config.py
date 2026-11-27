"""Application settings, read from environment variables with safe defaults."""
import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("rent_analyzer")
# HS256 signing keys shorter than 32 bytes are below the RFC 7518 recommendation
MIN_SECRET_LENGTH = 32


@dataclass(frozen=True)
class Settings:
    secret_key: str
    token_minutes: int
    database_path: Path
    model_dir: Path
    max_login_failures: int = 5
    lockout_seconds: int = 900


def database_path():
    return Path(os.environ.get("RENT_ANALYZER_DB", ROOT / "data" / "app.db"))


def load_settings():
    secret = os.environ.get("RENT_ANALYZER_SECRET")
    if secret and len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(f"RENT_ANALYZER_SECRET must be at least {MIN_SECRET_LENGTH} characters")
    if not secret:
        # A random key keeps local runs secure, but tokens stop working after a restart
        secret = secrets.token_urlsafe(32)
        log.warning("RENT_ANALYZER_SECRET is not set; using a temporary random key")
    return Settings(
        secret_key=secret,
        token_minutes=int(os.environ.get("RENT_ANALYZER_TOKEN_MINUTES", "30")),
        database_path=database_path(),
        model_dir=Path(os.environ.get("RENT_ANALYZER_MODELS", ROOT / "models")),
    )
