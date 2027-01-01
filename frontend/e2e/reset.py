"""Empties the TEST database and loads demo data for the end-to-end test."""

from sqlalchemy import make_url, text

from app.cli import seed_demo
from app.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, session_factory

url = make_url(get_settings().database_url)
if not (url.database or "").endswith("_test"):
    raise SystemExit("refusing to empty a database whose name does not end in _test")
with get_engine().begin() as connection:
    connection.execute(text(f"TRUNCATE {', '.join(Base.metadata.tables)} CASCADE"))
with session_factory()() as db:
    seed_demo(db, "e2e-only-password")
