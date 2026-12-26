from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine

from caelum.db import database_url
from caelum.models import Base

fileConfig(context.config.config_file_name, disable_existing_loggers=False)

SHARED_OPTIONS = {
    "target_metadata": Base.metadata,
    "include_object": alembic_helpers.include_object,
    "render_item": alembic_helpers.render_item,
}


def print_sql() -> None:
    context.configure(url=database_url(), literal_binds=True, **SHARED_OPTIONS)
    with context.begin_transaction():
        context.run_migrations()


# The PostGIS image puts its topology and tiger schemas on the search path.
# Without this, autogenerate sees their tables and tries to drop them.
ONLY_PUBLIC_SCHEMA = {"options": "-c search_path=public"}


def run_on_database() -> None:
    engine = create_engine(database_url(), connect_args=ONLY_PUBLIC_SCHEMA)
    with engine.connect() as connection:
        context.configure(connection=connection, **SHARED_OPTIONS)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    print_sql()
else:
    run_on_database()
