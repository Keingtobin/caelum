import logging
import os
import signal
import subprocess
import sys
import time
from copy import deepcopy
from threading import Event, Thread

import httpx
import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from caelum import poller
from caelum.db import database_url
from caelum.models import AlertRecord
from caelum.poller import SyncResult, poll_once, poll_until_stopped


def client_answering(*responses: httpx.Response) -> httpx.Client:
    remaining = list(responses)
    return httpx.Client(transport=httpx.MockTransport(lambda request: remaining.pop(0)))


def alert_count(engine) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(AlertRecord))


@pytest.fixture
def stop_after_rounds(monkeypatch):
    def configure(rounds: int) -> Event:
        stop = Event()
        waits = []

        def wait(seconds: float) -> None:
            waits.append(seconds)
            if len(waits) == rounds:
                stop.set()

        monkeypatch.setattr(stop, "wait", wait)
        return stop

    return configure


def test_poll_once_saves_the_feed(app_engine, sample_feed):
    client = client_answering(httpx.Response(200, json=sample_feed))

    assert poll_once(client, app_engine) == SyncResult(added=4, updated=0, removed=0, rejected=0)
    assert alert_count(app_engine) == 4


def add_zone(kind: str, code: str) -> None:
    admin = create_engine(database_url())
    with admin.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO zones VALUES "
                "(:kind, :code, 'Test', ST_GeomFromText(:shape, 4326), ST_GeomFromText(:shape, 4326))"
            ),
            {"kind": kind, "code": code, "shape": "MULTIPOLYGON(((0 0,0 1,1 1,1 0,0 0)))"},
        )
    admin.dispose()


def boundary_warnings(caplog) -> list[str]:
    return [
        record.getMessage()
        for record in caplog.records
        if record.levelno == logging.WARNING and "no boundary" in record.getMessage()
    ]


def zone_only_alerts(sample_feed) -> dict:
    return {
        "features": [
            feature for feature in sample_feed["features"] if feature["geometry"] is None
        ]
    }


def test_poll_once_warns_once_about_alerts_that_cannot_be_drawn(app_engine, sample_feed, caplog):
    feed = zone_only_alerts(sample_feed)
    alerts = poller.parse_feed(feed).alerts
    drawable, undrawable = alerts[0], alerts[1:]
    add_zone(*drawable.zones[0])
    missing = {zone for alert in undrawable for zone in alert.zones}
    only_drawable = set(drawable.zones) - missing
    assert missing and only_drawable

    poll_once(client_answering(httpx.Response(200, json=feed)), app_engine)

    [warning] = boundary_warnings(caplog)
    assert all(warning.count(f"{kind} {code}") == 1 for kind, code in missing)
    assert not any(f"{kind} {code}" in warning for kind, code in only_drawable)
    assert alert_count(app_engine) == len(alerts)


def test_poll_once_is_quiet_when_every_alert_can_be_drawn(app_engine, sample_feed, caplog):
    feed = zone_only_alerts(sample_feed)
    for zone in {alert.zones[0] for alert in poller.parse_feed(feed).alerts}:
        add_zone(*zone)

    poll_once(client_answering(httpx.Response(200, json=feed)), app_engine)

    assert boundary_warnings(caplog) == []


def test_poll_once_keeps_the_older_copy_of_a_skipped_alert(app_engine, sample_feed):
    broken = deepcopy(sample_feed)
    broken["features"][0]["properties"]["sent"] = "not a time"
    client = client_answering(
        httpx.Response(200, json=sample_feed), httpx.Response(200, json=broken)
    )

    poll_once(client, app_engine)

    assert poll_once(client, app_engine) == SyncResult(added=0, updated=3, removed=0, rejected=0)
    assert alert_count(app_engine) == 4


def test_loop_recovers_after_a_bad_response(app_engine, sample_feed, stop_after_rounds, caplog):
    client = client_answering(httpx.Response(503), httpx.Response(200, json=sample_feed))

    poll_until_stopped(client, app_engine, stop_after_rounds(2))

    assert "status 503" in caplog.text
    assert alert_count(app_engine) == 4


def test_loop_survives_an_unreachable_database(sample_feed, stop_after_rounds, caplog):
    unreachable = create_engine("postgresql+psycopg://nobody@127.0.0.1:1/none")
    client = client_answering(*[httpx.Response(200, json=sample_feed)] * 2)

    poll_until_stopped(client, unreachable, stop_after_rounds(2))

    assert caplog.text.count("Round failed") == 2


def test_loop_does_not_hide_bugs(app_engine, stop_after_rounds, monkeypatch):
    def buggy(*_):
        raise ZeroDivisionError

    monkeypatch.setattr(poller, "poll_once", buggy)

    with pytest.raises(ZeroDivisionError):
        poll_until_stopped(client_answering(), app_engine, stop_after_rounds(1))


def test_stopping_does_not_wait_for_the_next_round(monkeypatch):
    first_round_done = Event()

    def finish_round(*_):
        first_round_done.set()
        return SyncResult(0, 0, 0, 0)

    monkeypatch.setattr(poller, "poll_once", finish_round)
    stop = Event()
    loop = Thread(target=poll_until_stopped, args=(None, None, stop))
    loop.start()
    assert first_round_done.wait(5)

    stop.set()
    loop.join(timeout=2)

    assert not loop.is_alive()


def run_poller(**settings: str) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "caelum.poller"],
        env={**os.environ, **settings},
        stderr=subprocess.PIPE,
        text=True,
    )


def test_program_stops_cleanly_on_sigterm():
    process = run_poller(NWS_CONTACT="test@example.com")
    assert "Round failed" in process.stderr.readline()

    started = time.monotonic()
    process.send_signal(signal.SIGTERM)
    _, output = process.communicate(timeout=15)

    assert process.returncode == 0
    assert "Stopped" in output
    assert time.monotonic() - started < 5


def test_program_names_a_missing_setting():
    process = run_poller(NWS_CONTACT="")
    _, output = process.communicate(timeout=15)

    assert process.returncode == 1
    assert "NWS_CONTACT" in output
