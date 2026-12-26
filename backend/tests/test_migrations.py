from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from caelum.db import database_url
from caelum.models import Base

MODEL_TABLES = set(Base.metadata.tables)


def existing_tables() -> set[str]:
    engine = create_engine(database_url())
    try:
        return set(inspect(engine).get_table_names(schema="public"))
    finally:
        engine.dispose()


def test_migrations_match_models(alembic_config: Config):
    command.upgrade(alembic_config, "head")

    command.check(alembic_config)


def test_migrations_can_be_undone(alembic_config: Config):
    command.upgrade(alembic_config, "head")
    assert MODEL_TABLES <= existing_tables()

    command.downgrade(alembic_config, "base")
    assert MODEL_TABLES.isdisjoint(existing_tables())
