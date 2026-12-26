import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NamedTuple

logger = logging.getLogger(__name__)

CONUS_STATES = frozenset({
    "AL", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
    "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
    "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
})


MALFORMED_ALERT_ERRORS = (AttributeError, KeyError, TypeError, ValueError)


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


def parse_zone_url(url: str) -> ZoneRef:
    _, kind, code = url.rsplit("/", 2)
    return ZoneRef(kind, code)


def parse_alert(feature: dict[str, Any]) -> Alert:
    properties = feature["properties"]
    onset = properties.get("onset")
    ends = properties.get("ends")
    return Alert(
        id=properties["id"],
        status=properties["status"],
        message_type=properties["messageType"],
        event=properties["event"],
        headline=properties.get("headline"),
        description=properties.get("description"),
        instruction=properties.get("instruction"),
        area_desc=properties["areaDesc"],
        sender_name=properties["senderName"],
        severity=properties["severity"],
        urgency=properties["urgency"],
        certainty=properties["certainty"],
        sent=datetime.fromisoformat(properties["sent"]),
        effective=datetime.fromisoformat(properties["effective"]),
        onset=datetime.fromisoformat(onset) if onset else None,
        expires=datetime.fromisoformat(properties["expires"]),
        ends=datetime.fromisoformat(ends) if ends else None,
        zones=tuple(parse_zone_url(url) for url in properties["affectedZones"]),
        geometry=feature.get("geometry"),
    )


def is_conus(alert: Alert) -> bool:
    return any(zone.code[:2] in CONUS_STATES for zone in alert.zones)


def parse_feed(feed: dict[str, Any]) -> list[Alert]:
    features = feed["features"]
    kept = []
    skipped = 0
    for feature in features:
        try:
            alert = parse_alert(feature)
            if alert.status == "Actual" and is_conus(alert):
                kept.append(alert)
        except MALFORMED_ALERT_ERRORS as error:
            skipped += 1
            alert_id = feature.get("id") if isinstance(feature, dict) else None
            logger.warning("Skipped malformed alert %r: %r", alert_id, error)

    if skipped == len(features):
        raise FeedError("none of the alerts in the feed could be read")
    return kept
