import hashlib
import io
import zipfile

import httpx
import pytest
import shapefile
from alembic import command
from sqlalchemy import create_engine, text

from caelum import load_zones as loader
from caelum.db import database_url
from caelum.load_zones import ZoneFile, download, load_zones


def square(west: float, south: float) -> list[list[tuple[float, float]]]:
    return [[(west, south), (west, south + 1), (west + 1, south + 1), (west + 1, south), (west, south)]]


def shapefile_zip(fields: list[str], rows: list[tuple[tuple, list]]) -> bytes:
    parts = {extension: io.BytesIO() for extension in ("shp", "shx", "dbf")}
    with shapefile.Writer(**parts) as writer:
        for field in fields:
            writer.field(field, "C", 40)
        for values, polygon in rows:
            writer.record(*values)
            writer.poly(polygon)
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as files:
        for extension, content in parts.items():
            files.writestr(f"zones.{extension}", content.getvalue())
    return archive.getvalue()


FORECAST = shapefile_zip(["STATE", "ZONE", "NAME"], [
    (("CO", "001", "North"), square(-105, 40)),
    (("CO", "002", "Split"), square(-104, 40)),
    (("CO", "002", "Split"), square(-103, 40)),
])
COUNTY = shapefile_zip(["STATE", "FIPS", "COUNTYNAME"], [
    (("CO", "08013", "Boulder"), square(-105, 40)),
])


@pytest.fixture
def client(monkeypatch) -> httpx.Client:
    archives = {"forecast.zip": FORECAST, "county.zip": COUNTY}
    monkeypatch.setattr(loader, "ZONE_FILES", tuple(
        ZoneFile(path[:-4], path, hashlib.sha256(content).hexdigest())
        for path, content in archives.items()
    ))
    return httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=archives[request.url.path.rsplit("/")[-1]])
    ))


@pytest.fixture
def admin_engine(alembic_config):
    command.upgrade(alembic_config, "head")
    engine = create_engine(database_url())
    yield engine
    engine.dispose()


def test_zones_are_loaded_and_split_zones_are_merged(admin_engine, client):
    with admin_engine.begin() as connection:
        assert load_zones(connection, client) == 3

    with admin_engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT kind, code, name, ST_Area(geometry), ST_Area(simplified) FROM zones ORDER BY kind, code"
        )).all()

    assert [tuple(row) for row in rows] == [
        ("county", "COC013", "Boulder", pytest.approx(1), pytest.approx(1)),
        ("forecast", "COZ001", "North", pytest.approx(1), pytest.approx(1)),
        ("forecast", "COZ002", "Split", pytest.approx(2), pytest.approx(2)),
    ]


def test_loading_again_replaces_the_old_zones(admin_engine, client):
    for _ in range(2):
        with admin_engine.begin() as connection:
            assert load_zones(connection, client) == 3

    with admin_engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM zones")) == 3


def test_failed_load_keeps_the_old_zones(admin_engine, client, monkeypatch):
    with admin_engine.begin() as connection:
        load_zones(connection, client)

    broken = (*loader.ZONE_FILES[:1], ZoneFile("county", "county.zip", "wrong"))
    monkeypatch.setattr(loader, "ZONE_FILES", broken)
    with pytest.raises(ValueError, match="checksum"), admin_engine.begin() as connection:
        load_zones(connection, client)

    with admin_engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM zones")) == 3


def test_download_rejects_a_changed_file():
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"tampered")
    ))

    with pytest.raises(ValueError, match="checksum"):
        download(client, ZoneFile("fire", "fire.zip", "0" * 64))


def test_download_rejects_an_oversized_file(monkeypatch):
    monkeypatch.setattr(loader, "MAX_ZONE_FILE_BYTES", 4)
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"far too large")
    ))

    with pytest.raises(ValueError, match="larger"):
        download(client, ZoneFile("fire", "fire.zip", "0" * 64))


def test_download_accepts_a_file_with_the_right_checksum():
    content = b"zones"
    client = httpx.Client(transport=httpx.MockTransport(
        lambda request: httpx.Response(200, content=content)
    ))

    assert download(client, ZoneFile("fire", "fire.zip", hashlib.sha256(content).hexdigest())) == content
