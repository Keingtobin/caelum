from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from caelum import poller
from caelum.models import AlertRecord, AlertZone, FeedStatus
from caelum.nws import Alert, FeedError, ZoneRef, parse_feed
from caelum.poller import SyncResult, sync_alerts

AMITE = ZoneRef("county", "MSC005")
WILKINSON = ZoneRef("county", "MSC157")


@pytest.fixture
def alerts(sample_feed) -> list[Alert]:
    return parse_feed(sample_feed).alerts


def sync(engine: Engine, alerts: list[Alert], skipped_ids: frozenset[str] = frozenset()) -> SyncResult:
    with Session(engine) as session, session.begin():
        return sync_alerts(session, alerts, skipped_ids)


def stored_events(engine: Engine) -> dict[str, str]:
    with Session(engine) as session:
        return dict(session.execute(select(AlertRecord.id, AlertRecord.event)).all())


def stored_zones(session: Session, alert_id: str) -> set[ZoneRef]:
    return {ZoneRef(zone.kind, zone.code) for zone in session.get_one(AlertRecord, alert_id).zones}


def last_synced_at(engine: Engine) -> datetime | None:
    with Session(engine) as session:
        return session.scalar(select(FeedStatus.last_synced_at))


def test_first_sync_saves_every_field(app_engine, alerts):
    assert sync(app_engine, alerts) == SyncResult(added=4, updated=0, removed=0, rejected=0)

    with Session(app_engine) as session:
        for alert in alerts:
            record = session.get_one(AlertRecord, alert.id)
            for field in ("event", "headline", "instruction", "severity", "sent", "onset", "ends"):
                assert getattr(record, field) == getattr(alert, field)
            assert stored_zones(session, alert.id) == set(alert.zones)
            assert (record.geometry is None) == (alert.geometry is None)


def test_shape_is_stored_as_longitude_and_latitude(app_engine, alerts):
    tornado_warning = alerts[0]
    sync(app_engine, alerts)

    with Session(app_engine) as session:
        srid, longitude, latitude = session.execute(
            select(
                func.ST_SRID(AlertRecord.geometry),
                func.ST_X(func.ST_Centroid(AlertRecord.geometry)),
                func.ST_Y(func.ST_Centroid(AlertRecord.geometry)),
            ).where(AlertRecord.id == tornado_warning.id)
        ).one()

    assert srid == 4326
    assert -92 < longitude < -90
    assert 30 < latitude < 32


def test_repeating_a_sync_changes_nothing(app_engine, alerts):
    sync(app_engine, alerts)
    before = stored_events(app_engine)

    assert sync(app_engine, alerts) == SyncResult(added=0, updated=4, removed=0, rejected=0)
    assert stored_events(app_engine) == before


def test_changed_alert_is_updated_with_its_zones(app_engine, alerts):
    sync(app_engine, alerts)
    changed = replace(alerts[0], severity="Minor", zones=(AMITE, WILKINSON), geometry=None)

    sync(app_engine, [changed, *alerts[1:]])

    with Session(app_engine) as session:
        record = session.get_one(AlertRecord, changed.id)
        assert record.severity == "Minor"
        assert record.geometry is None
        assert stored_zones(session, changed.id) == {AMITE, WILKINSON}

    sync(app_engine, alerts)

    with Session(app_engine) as session:
        assert stored_zones(session, changed.id) == {AMITE}


def test_alert_that_left_the_feed_is_removed_with_its_zones(app_engine, alerts):
    sync(app_engine, alerts)

    assert sync(app_engine, alerts[1:]) == SyncResult(added=0, updated=3, removed=1, rejected=0)

    assert alerts[0].id not in stored_events(app_engine)
    with Session(app_engine) as session:
        zones = select(func.count()).where(AlertZone.alert_id == alerts[0].id)
        assert session.scalar(zones) == 0


def test_skipped_alert_keeps_its_older_copy_until_it_leaves_the_feed(app_engine, alerts):
    sync(app_engine, alerts)

    result = sync(app_engine, alerts[1:], frozenset({alerts[0].id, "never stored"}))

    assert result == SyncResult(added=0, updated=3, removed=0, rejected=0)
    assert stored_events(app_engine)[alerts[0].id] == "Tornado Warning"
    with Session(app_engine) as session:
        assert stored_zones(session, alerts[0].id) == set(alerts[0].zones)

    assert sync(app_engine, alerts[1:]) == SyncResult(added=0, updated=3, removed=1, rejected=0)
    assert alerts[0].id not in stored_events(app_engine)


@pytest.mark.parametrize("bad_values", [
    {"severity": None},
    {"severity": {"unexpected": "object"}},
    {"headline": "contains a \x00 character"},
    {"geometry": {"type": "Nonsense"}},
    {"geometry": {"type": "Polygon", "coordinates": "nowhere"}},
])
def test_rejected_alert_is_logged_and_the_rest_are_saved(app_engine, alerts, caplog, bad_values):
    bad = replace(alerts[0], **bad_values)

    result = sync(app_engine, [alerts[1], bad, *alerts[2:]])

    assert result == SyncResult(added=3, updated=0, removed=0, rejected=1)
    assert bad.id not in stored_events(app_engine)
    assert bad.id in caplog.text


def test_rejected_alert_keeps_its_older_copy(app_engine, alerts):
    sync(app_engine, alerts)

    sync(app_engine, [replace(alerts[0], event="Changed", severity=None), *alerts[1:]])

    assert stored_events(app_engine)[alerts[0].id] == "Tornado Warning"


def test_duplicate_zones_and_alerts_are_saved_once(app_engine, alerts):
    repeated = replace(alerts[0], zones=(AMITE, AMITE))

    sync(app_engine, [repeated, repeated])

    assert len(stored_events(app_engine)) == 1


@pytest.mark.parametrize("make_bad_feed, message", [
    (lambda alerts: [], "no alerts to save"),
    (lambda alerts: [replace(alert, severity=None) for alert in alerts], "rejected every alert"),
], ids=["empty", "all rejected"])
def test_unusable_feed_leaves_everything_as_it_was(app_engine, alerts, make_bad_feed, message):
    sync(app_engine, alerts)
    before = stored_events(app_engine), last_synced_at(app_engine)

    with pytest.raises(FeedError, match=message):
        sync(app_engine, make_bad_feed(alerts))

    assert (stored_events(app_engine), last_synced_at(app_engine)) == before


def test_lost_connection_fails_the_round_and_keeps_old_data(app_engine, alerts, monkeypatch):
    sync(app_engine, alerts)
    before = stored_events(app_engine), last_synced_at(app_engine)
    real_save_alert = poller.save_alert

    def save_then_disconnect(session: Session, alert: Alert) -> None:
        real_save_alert(session, replace(alert, event="Changed"))
        session.flush()
        if alert is alerts[2]:
            session.execute(text("SELECT pg_terminate_backend(pg_backend_pid())"))

    monkeypatch.setattr(poller, "save_alert", save_then_disconnect)
    with pytest.raises(OperationalError):
        sync(app_engine, alerts)

    assert (stored_events(app_engine), last_synced_at(app_engine)) == before


def test_sync_records_the_time(app_engine, alerts):
    assert last_synced_at(app_engine) is None

    sync(app_engine, alerts)
    first = last_synced_at(app_engine)
    sync(app_engine, alerts)

    assert datetime.now(UTC) - first < timedelta(minutes=1)
    assert last_synced_at(app_engine) > first


def test_full_feed_can_be_synced(app_engine, full_feed):
    alerts = parse_feed(full_feed).alerts

    assert sync(app_engine, alerts) == SyncResult(added=410, updated=0, removed=0, rejected=0)
    assert sync(app_engine, alerts) == SyncResult(added=0, updated=410, removed=0, rejected=0)
