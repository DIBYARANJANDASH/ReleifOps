import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_storage() -> Path:
    # Outside the project folder, so evidence is never synced or committed with the code.
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".local/share"
    return Path(base) / "ReliefOps/evidence"


def secrets_file() -> Path:
    """For the API key: outside the project, so it is not synced or committed."""
    return _default_storage().parent / "secrets.env"


class Settings(BaseSettings):
    # Later files win; real environment variables win over both.
    model_config = SettingsConfigDict(
        env_prefix="RELIEFOPS_", env_file=(".env", secrets_file()), extra="ignore"
    )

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
    # "fake" is keyword matching that runs locally and sends nothing anywhere.
    llm_provider: Literal["fake", "gemini", "openai"] = "fake"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = 30.0
    llm_max_attempts: int = 3
    # Limits are counted per process.
    logins_per_minute: int = 10  # per address and email; ten times this per address
    submissions_per_hour: int = 120  # reports plus uploads, per user
    api_docs: bool = True  # turn off in production
    static_dir: Path | None = None  # the built web app, when the API serves it

    @field_validator("static_dir", mode="before")
    @classmethod
    def empty_means_none(cls, value: object) -> object:
        return value or None

    storage_backend: Literal["local", "gcs"] = "local"
    gcs_bucket: str = ""
    osrm_url: str = ""  # empty: straight-line estimates only
    metrics_token: SecretStr = SecretStr("")  # empty: /metrics is not served
    worker_metrics_port: int = 0  # 0: off
    otlp_endpoint: str = ""  # empty: no traces are sent


@lru_cache
def get_settings() -> Settings:
    return Settings()
