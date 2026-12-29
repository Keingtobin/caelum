import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError

from caelum.db import database_url
from caelum.models import Base

MODEL_TABLES = set(Base.metadata.tables)

LOGINS = [
    pytest.param("caelum_app", "APP_DB_PASSWORD", "d9e4ab9bbb58", id="caelum_app"),
    pytest.param("caelum_api", "API_DB_PASSWORD", "5b1f0c7a92de", id="caelum_api"),
]
WEAK_LOGIN = "migrator_without_createrole"


def run_as_admin(*statements: str) -> None:
    engine = create_engine(database_url())
    try:
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))
    finally:
        engine.dispose()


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


@pytest.mark.parametrize(("login", "password_variable", "revision_before"), LOGINS)
def test_upgrade_takes_over_a_login_that_already_exists(
    alembic_config: Config, login: str, password_variable: str, revision_before: str
):
    run_as_admin(f"CREATE ROLE {login} NOLOGIN")

    command.upgrade(alembic_config, "head")

    engine = create_engine(
        database_url().set(username=login, password=os.environ[password_variable])
    )
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == login
            connection.execute(text("SELECT * FROM alerts"))
    finally:
        engine.dispose()


@pytest.fixture
def weak_login(alembic_config: Config) -> Iterator[str]:
    run_as_admin(f"CREATE ROLE {WEAK_LOGIN} LOGIN PASSWORD 'weak'")
    yield WEAK_LOGIN
    run_as_admin(f"DROP OWNED BY {WEAK_LOGIN}", f"DROP ROLE {WEAK_LOGIN}")


@pytest.mark.parametrize("already_exists", [False, True], ids=["create", "alter"])
@pytest.mark.parametrize(("login", "password_variable", "revision_before"), LOGINS)
def test_failing_to_set_up_a_login_does_not_reveal_its_password(
    alembic_config: Config,
    weak_login: str,
    monkeypatch: pytest.MonkeyPatch,
    login: str,
    password_variable: str,
    revision_before: str,
    already_exists: bool,
):
    command.upgrade(alembic_config, revision_before)
    run_as_admin(f"GRANT SELECT ON alembic_version TO {weak_login}")
    if already_exists:
        run_as_admin(f"CREATE ROLE {login}")

    try:
        with monkeypatch.context() as environment:
            environment.setenv("POSTGRES_USER", weak_login)
            environment.setenv("POSTGRES_PASSWORD", "weak")
            environment.setenv(password_variable, "leak-canary")
            with pytest.raises(DBAPIError) as failure:
                command.upgrade(alembic_config, "head")
    finally:
        if already_exists:
            run_as_admin(f"DROP ROLE {login}")

    message = str(failure.value)
    assert f"Could not set up the {login} login (SQLSTATE 42501)" in message
    assert "leak-canary" not in message
