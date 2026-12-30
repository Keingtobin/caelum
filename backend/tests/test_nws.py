from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta

import pytest

from caelum.nws import Alert, FeedError, ZoneRef, is_conus, parse_alert, parse_feed

TORNADO_WARNING = 0
SPECIAL_WEATHER_STATEMENT = 1
WINTER_STORM_WATCH = 2
TORNADO_WATCH = 3
ALASKA = 4
PUERTO_RICO = 5
MICRONESIA = 6
TEST_MESSAGE = 7


def forecast_zones(*codes: str) -> tuple[ZoneRef, ...]:
    return tuple(ZoneRef("forecast", code) for code in codes)


def test_parse_alert_reads_fields(sample_feed):
    alert = parse_alert(sample_feed["features"][TORNADO_WARNING])

    assert alert.id == "urn:oid:2.49.0.1.840.0.3a3adea04e8de437582ec0f8dcea5470d6a6e46d.001.1"
    assert alert.status == "Actual"
    assert alert.message_type == "Update"
    assert alert.event == "Tornado Warning"
    assert alert.area_desc == "Amite, MS"
    assert alert.sender_name == "NWS New Orleans LA"
    assert alert.severity == "Extreme"
    assert alert.urgency == "Immediate"
    assert alert.certainty == "Observed"
    assert alert.headline.startswith("Tornado Warning issued December 23")
    assert alert.instruction is None
    assert alert.zones == (ZoneRef("county", "MSC005"),)


def test_parse_alert_keeps_timezone(sample_feed):
    alert = parse_alert(sample_feed["features"][TORNADO_WARNING])

    assert alert.sent.utcoffset() == timedelta(hours=-6)
    assert alert.sent == datetime(2026, 12, 23, 13, 41, tzinfo=UTC)
    assert alert.expires == datetime(2026, 12, 23, 13, 51, tzinfo=UTC)


def test_parse_alert_null_onset_and_ends_become_none(sample_feed):
    alert = parse_alert(sample_feed["features"][TEST_MESSAGE])

    assert alert.onset is None
    assert alert.ends is None


def test_parse_alert_keeps_polygon_geometry(sample_feed):
    feature = sample_feed["features"][TORNADO_WARNING]
    alert = parse_alert(feature)

    assert alert.geometry["type"] == "Polygon"
    assert alert.geometry == feature["geometry"]


def test_parse_alert_zone_only_has_no_geometry(sample_feed):
    alert = parse_alert(sample_feed["features"][WINTER_STORM_WATCH])

    assert alert.geometry is None
    assert alert.zones[:3] == forecast_zones("CAZ108", "CAZ116", "CAZ117")


def test_parse_alert_zones_are_a_tuple(sample_feed):
    alert = parse_alert(sample_feed["features"][TORNADO_WATCH])

    assert isinstance(alert.zones, tuple)


def test_alert_is_frozen(sample_feed):
    alert = parse_alert(sample_feed["features"][TORNADO_WARNING])

    with pytest.raises(FrozenInstanceError):
        alert.event = "Changed"


@pytest.mark.parametrize("codes", [("CAZ108",), ("MSC005",), ("DCZ001",)])
def test_is_conus_true_for_conus_codes(sample_feed, codes):
    alert = replace(parse_alert(sample_feed["features"][TORNADO_WARNING]), zones=forecast_zones(*codes))

    assert is_conus(alert)


@pytest.mark.parametrize("codes", [("AKZ735",), ("HIZ001",), ("PRZ001",), ("FMZ023",), ("GUZ001", "MPZ001")])
def test_is_conus_false_for_non_conus_codes(sample_feed, codes):
    alert = replace(parse_alert(sample_feed["features"][TORNADO_WARNING]), zones=forecast_zones(*codes))

    assert not is_conus(alert)


def test_is_conus_true_when_any_code_in_conus(sample_feed):
    alert = replace(parse_alert(sample_feed["features"][TORNADO_WARNING]), zones=forecast_zones("AKZ735", "CAZ108"))

    assert is_conus(alert)


def test_parse_feed_keeps_conus_actual_alerts(sample_feed):
    alerts = parse_feed(sample_feed).alerts

    assert [alert.event for alert in alerts] == [
        "Tornado Warning",
        "Special Weather Statement",
        "Winter Storm Watch",
        "Tornado Watch",
    ]


def test_parse_feed_drops_non_conus_alerts(sample_feed):
    kept_ids = {alert.id for alert in parse_feed(sample_feed).alerts}

    for index in (ALASKA, PUERTO_RICO, MICRONESIA):
        assert sample_feed["features"][index]["properties"]["id"] not in kept_ids


def test_parse_feed_drops_non_actual_alerts(sample_feed):
    alerts = parse_feed(sample_feed).alerts

    assert sample_feed["features"][TEST_MESSAGE]["properties"]["id"] not in {alert.id for alert in alerts}
    assert all(alert.status == "Actual" for alert in alerts)


def test_parse_feed_drops_replaced_and_cancelled_alerts(sample_feed):
    feed = deepcopy(sample_feed)
    closed = feed["features"][WINTER_STORM_WATCH]["properties"]
    closed["urgency"] = "Past"

    parsed = parse_feed(feed)

    assert closed["id"] not in {alert.id for alert in parsed.alerts}
    assert len(parsed.alerts) == len(parse_feed(sample_feed).alerts) - 1
    assert parsed.skipped_ids == frozenset()


def test_parse_feed_parses_full_feed(full_feed):
    alerts = parse_feed(full_feed).alerts

    assert len(full_feed["features"]) == 449
    assert len(alerts) == 397
    assert all(isinstance(alert, Alert) for alert in alerts)


@pytest.mark.parametrize("path, value", [
    (("properties",), None),
    (("properties", "sent"), "not a time"),
    (("properties", "affectedZones"), None),
    (("properties", "affectedZones"), [None]),
    (("properties", "affectedZones"), ["https://api.weather.gov/zones/forecast/LAZ\ud800"]),
    (("properties", "id"), ["a list"]),
    (("properties", "headline"), "half a character: \ud800"),
    (("properties", "severity"), {"unexpected": "object"}),
    (("properties", "sent"), "9999-12-31T23:59:59-05:00"),
    (("properties", "ends"), "0001-01-01T00:00:00+05:00"),
    (("geometry",), {"type": "Point", "coordinates": [float("inf"), 40]}),
    (("geometry",), {"type": "Point", "coordinates": [float("nan"), 40]}),
])
def test_parse_feed_skips_and_logs_a_malformed_alert(sample_feed, caplog, path, value):
    feed = deepcopy(sample_feed)
    broken = feed["features"][TORNADO_WARNING]
    target = broken
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value

    alerts = parse_feed(feed).alerts

    assert [alert.event for alert in alerts] == [
        "Special Weather Statement",
        "Winter Storm Watch",
        "Tornado Watch",
    ]
    assert broken["id"] in caplog.text


def test_parse_feed_reports_the_ids_of_skipped_alerts(sample_feed):
    feed = deepcopy(sample_feed)
    broken = feed["features"][TORNADO_WARNING]["properties"]
    broken["sent"] = "not a time"

    assert parse_feed(feed).skipped_ids == {broken["id"]}


@pytest.mark.parametrize("feature", [
    "nonsense",
    {},
    {"properties": None},
    {"properties": {}},
    {"properties": {"id": None}},
    {"properties": {"id": ["a list"]}},
    {"properties": {"id": "half a character: \ud800"}},
])
def test_parse_feed_reports_no_id_that_cannot_be_read(sample_feed, feature):
    feed = {"features": [feature, *sample_feed["features"]]}

    assert parse_feed(feed).skipped_ids == frozenset()


def test_parse_feed_does_not_count_filtered_alerts_as_skipped(sample_feed):
    assert parse_feed(sample_feed).skipped_ids == frozenset()


def test_parse_feed_skips_an_alert_that_is_not_an_object(sample_feed):
    feed = {"features": ["nonsense", *sample_feed["features"]]}

    assert len(parse_feed(feed).alerts) == 4


def test_parse_feed_fails_when_every_alert_is_malformed():
    with pytest.raises(FeedError):
        parse_feed({"features": [{}, {}]})


def test_parse_alert_tells_fire_zones_from_forecast_zones(full_feed):
    zones = {zone for alert in parse_feed(full_feed).alerts for zone in alert.zones}

    assert {ZoneRef("fire", "TXZ229"), ZoneRef("forecast", "TXZ229")} <= zones
