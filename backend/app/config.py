from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RELIEFOPS_", env_file=".env", extra="ignore")

    # No password here: libpq reads it from pgpass.
    database_url: str = "postgresql+psycopg://reliefops@localhost:5432/reliefops"
    session_hours: int = 12
    cookie_secure: bool = True
    max_failed_logins: int = 5
    lockout_minutes: int = 15


@lru_cache
def get_settings() -> Settings:
    return Settings()
