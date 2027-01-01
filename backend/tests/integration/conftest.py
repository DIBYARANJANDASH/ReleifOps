"""These tests need the local PostgreSQL. They only ever touch a database ending in _test."""

import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text

TEST_URL = os.environ.get(
    "RELIEFOPS_TEST_DATABASE_URL",
    "postgresql+psycopg://reliefops@localhost:5432/reliefops_test",
)
if not (make_url(TEST_URL).database or "").endswith("_test"):
    raise RuntimeError("refusing to run: the test database name must end in _test")
os.environ["RELIEFOPS_DATABASE_URL"] = TEST_URL

from app.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_engine, session_factory  # noqa: E402
from app.domain.enums import Role  # noqa: E402
from app.main import create_app  # noqa: E402
from app.schemas.identity import NewUser  # noqa: E402
from app.services import users  # noqa: E402

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", TEST_URL)
    command.upgrade(config, "head")
    return config


@pytest.fixture(autouse=True)
def clean_database(alembic_config):
    tables = ", ".join(Base.metadata.tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture(autouse=True)
def evidence_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("RELIEFOPS_STORAGE_DIR", str(tmp_path / "evidence"))
    # Tests must never call a real model, whatever the local secrets file says.
    monkeypatch.setenv("RELIEFOPS_LLM_PROVIDER", "fake")
    # Tests sign in far more often than a person would; limits have their own tests.
    monkeypatch.setenv("RELIEFOPS_LOGINS_PER_MINUTE", "1000")
    monkeypatch.setenv("RELIEFOPS_SUBMISSIONS_PER_HOUR", "1000")
    for name in ("STORAGE_BACKEND", "OSRM_URL", "OTLP_ENDPOINT", "STATIC_DIR", "METRICS_TOKEN"):
        monkeypatch.setenv(f"RELIEFOPS_{name}", "local" if name == "STORAGE_BACKEND" else "")
    get_settings.cache_clear()
    yield tmp_path / "evidence"
    get_settings.cache_clear()


@pytest.fixture
def db():
    with session_factory()() as session:
        yield session


def new_user(email: str, *roles: Role) -> NewUser:
    return NewUser(
        email=email,
        display_name=email.split("@")[0],
        password=PASSWORD,
        roles=list(roles),
        reason="test setup",
    )


def make_org(name: str):
    with session_factory()() as session:
        return users.create_organization(session, name, new_user(f"admin@{name}.org", Role.ADMIN))


def client() -> TestClient:
    return TestClient(create_app(), base_url="https://testserver")


def signed_in(email: str, password: str = PASSWORD) -> TestClient:
    api = client()
    response = api.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    api.headers["X-CSRF-Token"] = api.cookies["reliefops_csrf"]
    return api


@pytest.fixture
def alpha():
    return make_org("alpha")


@pytest.fixture
def beta():
    return make_org("beta")
