from dataclasses import dataclass
from datetime import datetime
from typing import Any

CONUS_STATES = frozenset({
    "AL", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA",
    "ID", "IL", "IN", "IA", "KS", "KY", "LA", "ME", "MD", "MA",
    "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
    "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD",
    "TN", "TX", "UT", "VT", "VA", "WA", "WV", "WI", "WY",
})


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
    ugc: tuple[str, ...]
    geometry: dict[str, Any] | None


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
        ugc=tuple(properties["geocode"]["UGC"]),
        geometry=feature.get("geometry"),
    )


def is_conus(alert: Alert) -> bool:
    return any(code[:2] in CONUS_STATES for code in alert.ugc)


def parse_feed(feed: dict[str, Any]) -> list[Alert]:
    alerts = [parse_alert(feature) for feature in feed["features"]]
    return [
        alert for alert in alerts
        if alert.status == "Actual" and is_conus(alert)
    ]
