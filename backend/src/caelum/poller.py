import json
import logging
import os
import signal
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from threading import Event
from typing import Any

import httpx
from sqlalchemy import Engine, and_, delete, func, select
from sqlalchemy.exc import DataError, IntegrityError, InternalError, OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from caelum.db import create_db_engine
from caelum.models import AlertRecord, AlertZone, FeedStatus, Zone
from caelum.nws import Alert, FeedError, parse_feed

logger = logging.getLogger(__name__)

FEED_URL = "https://api.weather.gov/alerts/active"
FEED_PARAMS = {"region_type": "land"}
POLL_INTERVAL_SECONDS = 60
STALL_TIMEOUT_SECONDS = 10
DOWNLOAD_TIMEOUT_SECONDS = 30
MAX_FEED_BYTES = 20 * 1024 * 1024

REJECTED_BY_DATABASE = (DataError, IntegrityError, InternalError, ProgrammingError)


def create_client(contact: str) -> httpx.Client:
    return httpx.Client(
        headers={
            "User-Agent": f"caelum ({contact})",
            "Accept": "application/geo+json",
        },
        timeout=STALL_TIMEOUT_SECONDS,
    )


def download_feed(client: httpx.Client) -> bytes:
    deadline = time.monotonic() + DOWNLOAD_TIMEOUT_SECONDS
    body = bytearray()
    try:
        with client.stream("GET", FEED_URL, params=FEED_PARAMS) as response:
            if response.status_code != httpx.codes.OK:
                raise FeedError(f"NWS answered with status {response.status_code}")
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_FEED_BYTES:
                    raise FeedError(f"feed is larger than {MAX_FEED_BYTES} bytes")
                if time.monotonic() > deadline:
                    raise FeedError(f"download took over {DOWNLOAD_TIMEOUT_SECONDS} seconds")
    except httpx.HTTPError as error:
        raise FeedError(f"request failed: {error!r}") from error
    return bytes(body)


def fetch_feed(client: httpx.Client) -> dict[str, Any]:
    try:
        feed = json.loads(download_feed(client))
    except (ValueError, RecursionError) as error:
        raise FeedError("feed is not valid JSON") from error

    features = feed.get("features") if isinstance(feed, dict) else None
    if not isinstance(features, list):
        raise FeedError("feed has no list of alerts")
    if not features:
        raise FeedError("feed is empty")
    return feed


@dataclass(frozen=True)
class SyncResult:
    added: int
    updated: int
    removed: int
    rejected: int


def save_alert(session: Session, alert: Alert) -> None:
    values = asdict(alert)
    zones = set(values.pop("zones"))
    geometry = values.pop("geometry")
    session.merge(
        AlertRecord(
            **values,
            geometry=func.ST_GeomFromGeoJSON(json.dumps(geometry)) if geometry else None,
            zones=[AlertZone(alert_id=alert.id, kind=zone.kind, code=zone.code) for zone in zones],
        )
    )


def sync_alerts(
    session: Session, alerts: list[Alert], skipped_ids: frozenset[str] = frozenset()
) -> SyncResult:
    if not alerts:
        raise FeedError("no alerts to save, so nothing was changed")

    stored_ids = set(session.scalars(select(AlertRecord.id)))
    added = updated = rejected = 0
    for alert in alerts:
        try:
            with session.begin_nested():
                save_alert(session, alert)
        except REJECTED_BY_DATABASE as error:
            rejected += 1
            logger.warning("Database rejected alert %r: %s", alert.id, error.orig)
        else:
            if alert.id in stored_ids:
                updated += 1
            else:
                added += 1

    if rejected == len(alerts):
        raise FeedError("the database rejected every alert")

    removed_ids = stored_ids - {alert.id for alert in alerts} - skipped_ids
    session.execute(delete(AlertRecord).where(AlertRecord.id.in_(removed_ids)))
    session.merge(FeedStatus(id=1, last_synced_at=datetime.now(UTC)))
    return SyncResult(added, updated, len(removed_ids), rejected)


def warn_about_undrawable_alerts(engine: Engine) -> None:
    drawable_ids = select(AlertZone.alert_id).join(
        Zone, and_(Zone.kind == AlertZone.kind, Zone.code == AlertZone.code)
    )
    missing_zones = (
        select(AlertZone.kind, AlertZone.code)
        .join(AlertRecord)
        .where(AlertRecord.geometry.is_(None), AlertRecord.id.not_in(drawable_ids))
        .distinct()
        .order_by(AlertZone.kind, AlertZone.code)
    )
    try:
        with Session(engine) as session:
            zones = session.execute(missing_zones).all()
    except OperationalError as error:
        logger.warning("Could not check for missing boundaries: %s", error)
        return
    if zones:
        names = ", ".join(f"{kind} {code}" for kind, code in zones)
        logger.warning("Some alerts cannot be drawn, no boundary for zones: %r", names)


def poll_once(client: httpx.Client, engine: Engine) -> SyncResult:
    feed = parse_feed(fetch_feed(client))
    with Session(engine) as session, session.begin():
        result = sync_alerts(session, feed.alerts, feed.skipped_ids)
    warn_about_undrawable_alerts(engine)
    return result


def poll_until_stopped(client: httpx.Client, engine: Engine, stop: Event) -> None:
    while not stop.is_set():
        try:
            result = poll_once(client, engine)
        except (FeedError, OperationalError) as error:
            logger.error("Round failed, keeping the existing alerts: %s", error)
        else:
            logger.info(
                "Synced: added %d, updated %d, removed %d, rejected %d",
                result.added, result.updated, result.removed, result.rejected,
            )
        stop.wait(POLL_INTERVAL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    contact = os.environ.get("NWS_CONTACT")
    if not contact:
        raise SystemExit("Set NWS_CONTACT to an email address NWS can reach you at")

    stop = Event()
    for signal_number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signal_number, lambda *_: stop.set())

    engine = create_db_engine(statement_timeout_seconds=30)
    with create_client(contact) as client:
        poll_until_stopped(client, engine, stop)
    engine.dispose()
    logger.info("Stopped")


if __name__ == "__main__":
    main()
