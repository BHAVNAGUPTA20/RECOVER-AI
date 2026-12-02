"""Environment-based configuration.

All settings come from environment variables (optionally loaded from a local
``.env`` file). No secrets are hard-coded. Development defaults are safe for a
local synthetic demo only.
"""
from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
INSTANCE_DIR = Path(os.environ.get("RECOVER_INSTANCE_DIR", ROOT_DIR / "instance"))

VERSION = "1.0.0-mvp"


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    v = os.environ.get(name)
    if v is None:
        return default
    return v.strip().lower() in {"1", "true", "yes", "on"}


def _persistent_secret(filename: str) -> str:
    """Generate a per-installation secret for local development, stored in instance/.

    Production deployments must supply secrets through environment variables or a
    secrets manager instead.
    """
    INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
    p = INSTANCE_DIR / filename
    if p.exists():
        return p.read_text().strip()
    value = secrets.token_urlsafe(48)
    p.write_text(value)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass
    return value


@dataclass
class Settings:
    environment: str = field(default_factory=lambda: os.environ.get("RECOVER_ENV", "development"))
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "RECOVER_DATABASE_URL", f"sqlite:///{(INSTANCE_DIR / 'recover_ai.sqlite3').as_posix()}"
        )
    )
    field_encryption_key: str = field(default_factory=lambda: os.environ.get("RECOVER_FIELD_KEY", ""))
    password_iterations: int = field(default_factory=lambda: int(os.environ.get("RECOVER_PBKDF2_ITERATIONS", "390000")))
    session_idle_minutes: int = field(default_factory=lambda: int(os.environ.get("RECOVER_SESSION_IDLE_MIN", "30")))
    session_absolute_hours: int = field(default_factory=lambda: int(os.environ.get("RECOVER_SESSION_MAX_HOURS", "10")))
    max_failed_logins: int = field(default_factory=lambda: int(os.environ.get("RECOVER_MAX_FAILED_LOGINS", "5")))
    lockout_minutes: int = field(default_factory=lambda: int(os.environ.get("RECOVER_LOCKOUT_MIN", "15")))
    cookie_secure: bool = field(default_factory=lambda: _bool("RECOVER_COOKIE_SECURE", False))
    demo_mode: bool = field(default_factory=lambda: _bool("RECOVER_DEMO_MODE", True))
    background_jobs: bool = field(default_factory=lambda: _bool("RECOVER_BACKGROUND_JOBS", True))
    job_interval_seconds: int = field(default_factory=lambda: int(os.environ.get("RECOVER_JOB_INTERVAL_SEC", "120")))
    break_glass_minutes: int = field(default_factory=lambda: int(os.environ.get("RECOVER_BREAK_GLASS_MIN", "60")))
    # AI provider: "none" (deterministic, default), "gemini", "anthropic", "openai"
    ai_provider: str = field(default_factory=lambda: os.environ.get("RECOVER_AI_PROVIDER", "none"))
    ai_model: str = field(default_factory=lambda: os.environ.get("RECOVER_AI_MODEL", ""))
    ai_api_key: str = field(default_factory=lambda: os.environ.get("RECOVER_AI_API_KEY", ""))
    # ABDM: "mock" | "sandbox" | "production"
    abdm_mode: str = field(default_factory=lambda: os.environ.get("RECOVER_ABDM_MODE", "mock"))
    log_level: str = field(default_factory=lambda: os.environ.get("RECOVER_LOG_LEVEL", "INFO"))
    frontend_dist: Path = field(default_factory=lambda: Path(os.environ.get("RECOVER_FRONTEND_DIST", ROOT_DIR / "frontend" / "dist")))

    def __post_init__(self) -> None:
        if not self.field_encryption_key:
            if self.environment == "production":
                raise RuntimeError("RECOVER_FIELD_KEY must be set in production")
            self.field_encryption_key = _persistent_secret("field.key")
        if self.environment == "production" and self.database_url.startswith("sqlite"):
            raise RuntimeError("SQLite is for local development/demo only; configure PostgreSQL for production")

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
        _settings = Settings()
    return _settings


def override_settings(**kwargs) -> Settings:
    """Used by tests to replace settings before the engine is created."""
    global _settings
    _settings = Settings(**kwargs)
    return _settings
