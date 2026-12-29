import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from caelum.api import app, get_session
from caelum.db import database_url
from caelum.nws import parse_feed
from caelum.poller import sync_alerts

SQUARES = {
    ("forecast", "CAZ108"): "MULTIPOLYGON(((-120 40,-120 41,-119 41,-119 40,-120 40)))",
    ("forecast", "CAZ116"): "MULTIPOLYGON(((-119 40,-119 41,-118 41,-118 40,-119 40)))",
    ("fire", "CAZ117"): "MULTIPOLYGON(((-10 10,-10 11,-9 11,-9 10,-10 10)))",
}


@pytest.fixture
def client(api_engine) -> TestClient:
    def session_for_tests():
        with Session(api_engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_for_tests
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def saved_alerts(app_engine, sample_feed):
    admin = create_engine(database_url())
    with admin.begin() as connection:
        for (kind, code), shape in SQUARES.items():
            connection.execute(
                text(
                    "INSERT INTO zones VALUES "
                    "(:kind, :code, 'Test', ST_GeomFromText(:shape, 4326), ST_GeomFromText(:shape, 4326))"
                ),
                {"kind": kind, "code": code, "shape": shape},
            )
    admin.dispose()
    alerts = parse_feed(sample_feed).alerts
    with Session(app_engine) as session, session.begin():
        sync_alerts(session, alerts)
    return alerts


def features_by_event(client: TestClient) -> dict[str, dict]:
    features = client.get("/api/alerts").json()["features"]
    return {feature["properties"]["event"]: feature for feature in features}


def test_empty_database_gives_an_empty_collection(client):
    response = client.get("/api/alerts")

    assert response.status_code == 200
    assert response.json() == {
        "type": "FeatureCollection", "last_synced_at": None, "features": [],
    }


def test_alerts_are_served_as_cacheable_geojson(client, saved_alerts):
    response = client.get("/api/alerts")

    assert response.headers["content-type"] == "application/geo+json"
    assert response.headers["cache-control"] == "public, max-age=30"
    assert response.json()["last_synced_at"] is not None
    assert len(response.json()["features"]) == len(saved_alerts)


def test_alert_with_its_own_shape_keeps_it(client, saved_alerts):
    feature = features_by_event(client)["Tornado Warning"]

    assert feature["geometry"]["type"] == "Polygon"
    assert feature["properties"]["severity"] == "Extreme"
    assert feature["properties"]["expires"] == "2026-12-23T13:51:00+00:00"


def test_alert_without_a_shape_is_drawn_from_its_zones(client, saved_alerts):
    geometry = features_by_event(client)["Winter Storm Watch"]["geometry"]

    longitudes = {point[0] for point in geometry["coordinates"][0]}
    assert geometry["type"] == "Polygon"
    assert (min(longitudes), max(longitudes)) == (-120, -118)


def test_alert_with_unknown_zones_is_still_listed(client, saved_alerts):
    assert features_by_event(client)["Tornado Watch"]["geometry"] is None


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_does_not_publish_its_documentation(client, path):
    assert client.get(path).status_code == 404
