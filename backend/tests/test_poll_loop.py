import os
import signal
import subprocess
import sys
import time
from threading import Event, Thread

import httpx
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from caelum import poller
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
