import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def sample_feed() -> dict[str, Any]:
    return load_fixture("sample_feed.json")


@pytest.fixture(scope="session")
def full_feed() -> dict[str, Any]:
    return load_fixture("full_feed.json")
