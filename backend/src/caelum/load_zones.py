import hashlib
import io
import json
import logging
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import httpx
import shapefile
from sqlalchemy import Connection, text

from caelum.db import create_db_engine

logger = logging.getLogger(__name__)

DOWNLOAD_URL = "https://www.weather.gov/source/gis/Shapefiles"
SIMPLIFY_TOLERANCE_DEGREES = 0.01
MAX_ZONE_FILE_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class ZoneFile:
    kind: str
    path: str
    sha256: str


# New versions are listed at https://www.weather.gov/gis/AWIPSShapefiles
ZONE_FILES = (
    ZoneFile("forecast", "WSOM/z_16ap26.zip", "010dc5eab64b6e326c969e252bd016f56a037b0444df8303658707bca4cc7fd8"),
    ZoneFile("county", "County/c_16ap26.zip", "503f9d697a97bdbfd8a7cfe6b3b666801f43392fa220294987a68cac0bd3f03b"),
    ZoneFile("fire", "WSOM/fz16ap26.zip", "daeb5cf94f8cd9ee850d6d142f1d98c77e6a7234f021a6b4c7aeba5763fd7486"),
)


@dataclass(frozen=True)
class ZonePiece:
    kind: str
    code: str
    name: str
    geometry: dict[str, Any]


def download(client: httpx.Client, zone_file: ZoneFile) -> bytes:
    body = bytearray()
    with client.stream("GET", f"{DOWNLOAD_URL}/{zone_file.path}") as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            body += chunk
            if len(body) > MAX_ZONE_FILE_BYTES:
                raise ValueError(f"{zone_file.path} is larger than {MAX_ZONE_FILE_BYTES} bytes")
    checksum = hashlib.sha256(body).hexdigest()
    if checksum != zone_file.sha256:
        raise ValueError(f"{zone_file.path} has unexpected checksum {checksum}")
    return bytes(body)


def zone_code_and_name(kind: str, record: dict[str, Any]) -> tuple[str, str]:
    if kind == "county":
        return f"{record['STATE']}C{record['FIPS'][-3:]}", record["COUNTYNAME"]
    return f"{record['STATE']}Z{record['ZONE']}", record["NAME"]


def read_pieces(kind: str, archive: bytes) -> Iterator[ZonePiece]:
    with zipfile.ZipFile(io.BytesIO(archive)) as files:
        base_name = next(name[:-4] for name in files.namelist() if name.endswith(".shp"))
        parts = {
            extension: io.BytesIO(files.read(f"{base_name}.{extension}"))
            for extension in ("shp", "shx", "dbf")
        }
    with shapefile.Reader(**parts) as reader:
        for item in reader.iterShapeRecords():
            code, name = zone_code_and_name(kind, item.record.as_dict())
            yield ZonePiece(kind, code, name, item.shape.__geo_interface__)


def replace_zones(connection: Connection, pieces: Iterator[ZonePiece]) -> int:
    connection.execute(text("""
        CREATE TEMPORARY TABLE zone_pieces (
            kind text, code text, name text, geometry geometry(Geometry, 4326)
        ) ON COMMIT DROP
    """))
    insert = text("""
        INSERT INTO zone_pieces
        VALUES (:kind, :code, :name, ST_MakeValid(ST_GeomFromGeoJSON(:geometry)))
    """)
    for piece in pieces:
        connection.execute(insert, {
            "kind": piece.kind,
            "code": piece.code,
            "name": piece.name,
            "geometry": json.dumps(piece.geometry),
        })

    connection.execute(text("DELETE FROM zones"))
    # Neighbouring zones are simplified together so their shared borders
    # still line up afterwards.
    return connection.execute(text("""
        WITH merged AS (
            SELECT kind, code, min(name) AS name,
                   ST_Multi(ST_CollectionExtract(ST_Union(geometry), 3)) AS geometry
            FROM zone_pieces
            GROUP BY kind, code
        ), simplified AS (
            SELECT *, ST_CoverageSimplify(geometry, :tolerance) OVER (PARTITION BY kind) AS simplified
            FROM merged
        )
        INSERT INTO zones (kind, code, name, geometry, simplified)
        SELECT kind, code, name, geometry,
               CASE WHEN ST_IsEmpty(simplified) THEN geometry ELSE ST_Multi(simplified) END
        FROM simplified
    """), {"tolerance": SIMPLIFY_TOLERANCE_DEGREES}).rowcount


def load_zones(connection: Connection, client: httpx.Client) -> int:
    def all_pieces() -> Iterator[ZonePiece]:
        for zone_file in ZONE_FILES:
            logger.info("Loading %s zones from %s", zone_file.kind, zone_file.path)
            yield from read_pieces(zone_file.kind, download(client, zone_file))

    return replace_zones(connection, all_pieces())


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    engine = create_db_engine()
    with httpx.Client(headers={"User-Agent": "caelum"}, timeout=60) as client:
        with engine.begin() as connection:
            count = load_zones(connection, client)
    logger.info("Loaded %d zones", count)


if __name__ == "__main__":
    main()
