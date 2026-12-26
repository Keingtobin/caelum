import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config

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
