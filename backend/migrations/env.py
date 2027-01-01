from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine

from app.config import get_settings
from app.db import models  # noqa: F401  registers the tables
from app.db.base import Base

url = context.config.get_main_option("sqlalchemy.url") or get_settings().database_url

with create_engine(url).connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        # Skips PostGIS's own tables and handles spatial columns and indexes.
        include_object=alembic_helpers.include_object,
        process_revision_directives=alembic_helpers.writer,
        render_item=alembic_helpers.render_item,
    )
    with context.begin_transaction():
        context.run_migrations()
