import json
import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine

from caelum.db import database_url

FIXTURES = Path(__file__).parent / "fixtures"
ALEMBIC_INI = Path(__file__).parent.parent / "alembic.ini"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def sample_feed() -> dict[str, Any]:
    return load_fixture("sample_feed.json")


@pytest.fixture(scope="session")
def full_feed() -> dict[str, Any]:
    return load_fixture("full_feed.json")


@pytest.fixture
def alembic_config() -> Iterator[Config]:
    config = Config(ALEMBIC_INI)
    command.downgrade(config, "base")
    yield config
    command.downgrade(config, "base")


def engine_for_login(config: Config, username: str, password_variable: str) -> Iterator[Engine]:
    command.upgrade(config, "head")
    engine = create_engine(
        database_url().set(username=username, password=os.environ[password_variable])
    )
    yield engine
    engine.dispose()


@pytest.fixture
def app_engine(alembic_config: Config) -> Iterator[Engine]:
    yield from engine_for_login(alembic_config, "caelum_app", "APP_DB_PASSWORD")


@pytest.fixture
def api_engine(alembic_config: Config) -> Iterator[Engine]:
    yield from engine_for_login(alembic_config, "caelum_api", "API_DB_PASSWORD")
