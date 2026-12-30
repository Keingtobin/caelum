import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, NamedTuple

logger = logging.getLogger(__name__)

CONUS_STATES = frozenset({
    "AL", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
    "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
    "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
})


MALFORMED_ALERT_ERRORS = (AttributeError, KeyError, OverflowError, TypeError, ValueError)


class FeedError(Exception):
    pass


class ZoneRef(NamedTuple):
    kind: str
    code: str


@dataclass(frozen=True)
class Alert:
    id: str
    status: str
    message_type: str
    event: str
    headline: str | None
    description: str | None
    instruction: str | None
    area_desc: str
    sender_name: str
    severity: str
    urgency: str
    certainty: str
    sent: datetime
    effective: datetime
    onset: datetime | None
    expires: datetime
    ends: datetime | None
    zones: tuple[ZoneRef, ...]
    geometry: dict[str, Any] | None


@dataclass(frozen=True)
class ParsedFeed:
    alerts: list[Alert]
    skipped_ids: frozenset[str]


def parse_text(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"expected text, got {type(value).__name__}")
    value.encode()
    return value


def parse_time(value: str) -> datetime:
    time = datetime.fromisoformat(value)
    # Times that leave years 1 to 9999 in UTC can be saved but not read back.
    time.astimezone(UTC)
    return time


def parse_geometry(value: Any) -> dict[str, Any] | None:
    json.dumps(value, allow_nan=False)
    return value


def parse_zone_url(url: str) -> ZoneRef:
    _, kind, code = parse_text(url).rsplit("/", 2)
    return ZoneRef(kind, code)


def parse_alert(feature: dict[str, Any]) -> Alert:
    properties = feature["properties"]
    onset = properties.get("onset")
    ends = properties.get("ends")
    return Alert(
        id=parse_text(properties["id"]),
        status=parse_text(properties["status"]),
        message_type=parse_text(properties["messageType"]),
        event=parse_text(properties["event"]),
        headline=parse_text(properties.get("headline")),
        description=parse_text(properties.get("description")),
        instruction=parse_text(properties.get("instruction")),
        area_desc=parse_text(properties["areaDesc"]),
        sender_name=parse_text(properties["senderName"]),
        severity=parse_text(properties["severity"]),
        urgency=parse_text(properties["urgency"]),
        certainty=parse_text(properties["certainty"]),
        sent=parse_time(properties["sent"]),
        effective=parse_time(properties["effective"]),
        onset=parse_time(onset) if onset else None,
        expires=parse_time(properties["expires"]),
        ends=parse_time(ends) if ends else None,
        zones=tuple(parse_zone_url(url) for url in properties["affectedZones"]),
        geometry=parse_geometry(feature.get("geometry")),
    )


def is_conus(alert: Alert) -> bool:
    return any(zone.code[:2] in CONUS_STATES for zone in alert.zones)


def read_alert_id(feature: Any) -> str | None:
    try:
        return parse_text(feature["properties"]["id"])
    except MALFORMED_ALERT_ERRORS:
        return None


def parse_feed(feed: dict[str, Any]) -> ParsedFeed:
    features = feed["features"]
    kept = []
    skipped = 0
    skipped_ids = set()
    for feature in features:
        try:
            alert = parse_alert(feature)
            if alert.status == "Actual" and alert.urgency != "Past" and is_conus(alert):
                kept.append(alert)
        except MALFORMED_ALERT_ERRORS as error:
            skipped += 1
            skipped_ids.add(read_alert_id(feature))
            alert_id = feature.get("id") if isinstance(feature, dict) else None
            logger.warning("Skipped malformed alert %r: %r", alert_id, error)

    if skipped == len(features):
        raise FeedError("none of the alerts in the feed could be read")
    return ParsedFeed(kept, frozenset(skipped_ids - {None}))
