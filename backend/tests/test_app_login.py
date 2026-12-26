import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from caelum.db import database_url
from caelum.models import Base

INSERT_ALERT = """
    INSERT INTO alerts (
        id, status, message_type, event, area_desc, sender_name,
        severity, urgency, certainty, sent, effective, expires
    ) VALUES (
        'test-alert', 'Actual', 'Alert', 'Test', 'Test County', 'NWS Test',
        'Minor', 'Expected', 'Likely', now(), now(), now()
    )
"""


@pytest.fixture
def app_engine(alembic_config: Config) -> Iterator[Engine]:
    command.upgrade(alembic_config, "head")
    engine = create_engine(
        database_url().set(
            username="caelum_app",
            password=os.environ["APP_DB_PASSWORD"],
        )
    )
    yield engine
    engine.dispose()


def test_app_can_read_and_write_alerts(app_engine: Engine):
    with app_engine.begin() as connection:
        connection.execute(text(INSERT_ALERT))
        connection.execute(text("INSERT INTO alert_zones VALUES ('test-alert', 'COZ001')"))
        connection.execute(text("UPDATE alerts SET severity = 'Severe'"))
        assert connection.scalar(text("SELECT severity FROM alerts")) == "Severe"

        connection.execute(text("DELETE FROM alerts"))
        assert connection.scalar(text("SELECT count(*) FROM alert_zones")) == 0


@pytest.mark.parametrize("table", Base.metadata.tables)
def test_app_can_read_every_model_table(app_engine: Engine, table: str):
    with app_engine.connect() as connection:
        connection.execute(text(f"SELECT * FROM {table}"))


def test_feed_status_only_ever_has_one_row(app_engine: Engine):
    insert = "INSERT INTO feed_status VALUES (:id, now())"
    with app_engine.begin() as connection:
        connection.execute(text(insert), {"id": 1})
        connection.execute(text("UPDATE feed_status SET last_synced_at = now()"))

    for row_id in (1, 2):
        with app_engine.connect() as connection, pytest.raises(IntegrityError):
            connection.execute(text(insert), {"id": row_id})


@pytest.mark.parametrize("statement", [
    "DROP TABLE alerts CASCADE",
    "TRUNCATE alerts CASCADE",
    "DELETE FROM feed_status",
    "ALTER TABLE alerts ADD COLUMN extra text",
    "CREATE TABLE extra (id int)",
    "SELECT * FROM alembic_version",
    "UPDATE alembic_version SET version_num = 'x'",
    "CREATE ROLE extra",
    "COPY alerts TO PROGRAM 'cat'",
    "SELECT pg_read_file('/etc/passwd')",
])
def test_app_cannot_do_anything_else(app_engine: Engine, statement: str):
    with app_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied|must be owner"):
            connection.execute(text(statement))
