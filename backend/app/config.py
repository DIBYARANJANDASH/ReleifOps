import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_storage() -> Path:
    # Outside the project folder, so evidence is never synced or committed with the code.
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share"
    return Path(base) / "ReliefOps/evidence"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RELIEFOPS_", env_file=".env", extra="ignore")

    # No password here: libpq reads it from pgpass.
    database_url: str = "postgresql+psycopg://reliefops@localhost:5432/reliefops"
    session_hours: int = 12
    cookie_secure: bool = True
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    storage_dir: Path = Field(default_factory=_default_storage)
    max_evidence_bytes: int = 10 * 1024 * 1024
    max_evidence_per_report: int = 10
    job_max_attempts: int = 3
    job_lease_seconds: int = 300


@lru_cache
def get_settings() -> Settings:
    return Settings()
