import pytest
from sqlalchemy import Engine, Table, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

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


def test_app_can_read_and_write_alerts(app_engine: Engine):
    with app_engine.begin() as connection:
        connection.execute(text(INSERT_ALERT))
        connection.execute(text("INSERT INTO alert_zones (alert_id, kind, code) VALUES ('test-alert', 'forecast', 'COZ001')"))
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
    "DELETE FROM zones",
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


@pytest.mark.parametrize("table", Base.metadata.tables)
def test_api_can_read_every_model_table(api_engine: Engine, table: str):
    with api_engine.connect() as connection:
        connection.execute(text(f"SELECT * FROM {table}"))


@pytest.mark.parametrize("table", Base.metadata.tables.values(), ids=str)
@pytest.mark.parametrize("statement", [
    "INSERT INTO {table} DEFAULT VALUES",
    "UPDATE {table} SET {column} = {column}",
    "DELETE FROM {table}",
    "TRUNCATE {table} CASCADE",
])
def test_api_cannot_change_any_model_table(api_engine: Engine, statement: str, table: Table):
    column = table.columns.keys()[0]
    with api_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            connection.execute(text(statement.format(table=table.name, column=column)))


@pytest.mark.parametrize("statement", [
    "CREATE TABLE extra (id int)",
    "SELECT * FROM alembic_version",
    "CREATE ROLE extra",
])
def test_api_cannot_do_anything_else(api_engine: Engine, statement: str):
    with api_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            connection.execute(text(statement))
