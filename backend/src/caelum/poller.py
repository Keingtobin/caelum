import json
import logging
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DataError, IntegrityError, InternalError, ProgrammingError
from sqlalchemy.orm import Session

from caelum.models import AlertRecord, AlertZone, FeedStatus
from caelum.nws import Alert, FeedError

logger = logging.getLogger(__name__)

FEED_URL = "https://api.weather.gov/alerts/active"
FEED_PARAMS = {"region_type": "land"}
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
    zone_codes = set(values.pop("ugc"))
    geometry = values.pop("geometry")
    session.merge(
        AlertRecord(
            **values,
            geometry=func.ST_GeomFromGeoJSON(json.dumps(geometry)) if geometry else None,
            zones=[AlertZone(alert_id=alert.id, ugc=code) for code in zone_codes],
        )
    )


def sync_alerts(session: Session, alerts: list[Alert]) -> SyncResult:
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

    removed_ids = stored_ids - {alert.id for alert in alerts}
    session.execute(delete(AlertRecord).where(AlertRecord.id.in_(removed_ids)))
    session.merge(FeedStatus(id=1, last_synced_at=datetime.now(UTC)))
    return SyncResult(added, updated, len(removed_ids), rejected)
