import json
from collections.abc import Iterator
from functools import cache
from typing import Annotated, Any

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, Row, and_, func, select
from sqlalchemy.orm import Session

from caelum.db import create_db_engine
from caelum.models import AlertRecord, AlertZone, FeedStatus, Zone

STATEMENT_TIMEOUT_SECONDS = 15
CACHE_SECONDS = 30
COORDINATE_DECIMALS = 4

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@cache
def get_engine() -> Engine:
    return create_db_engine(STATEMENT_TIMEOUT_SECONDS)


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session


DatabaseSession = Annotated[Session, Depends(get_session)]

ALERT_PROPERTIES = (
    AlertRecord.id,
    AlertRecord.event,
    AlertRecord.headline,
    AlertRecord.description,
    AlertRecord.instruction,
    AlertRecord.area_desc,
    AlertRecord.sender_name,
    AlertRecord.severity,
    AlertRecord.urgency,
    AlertRecord.certainty,
    AlertRecord.sent,
    AlertRecord.onset,
    AlertRecord.expires,
    AlertRecord.ends,
)

SHAPE_FROM_ZONES = (
    select(func.ST_Union(Zone.simplified))
    .join(AlertZone, and_(AlertZone.kind == Zone.kind, AlertZone.code == Zone.code))
    .where(AlertZone.alert_id == AlertRecord.id)
    .scalar_subquery()
)

ALERTS_WITH_SHAPES = select(
    *ALERT_PROPERTIES,
    func.ST_AsGeoJSON(
        func.coalesce(AlertRecord.geometry, SHAPE_FROM_ZONES), COORDINATE_DECIMALS
    ).label("shape"),
).order_by(AlertRecord.sent.desc(), AlertRecord.id)


def to_feature(row: Row) -> dict[str, Any]:
    properties = row._asdict()
    shape = properties.pop("shape")
    for name in ("sent", "onset", "expires", "ends"):
        if properties[name] is not None:
            properties[name] = properties[name].isoformat()
    return {
        "type": "Feature",
        "geometry": json.loads(shape) if shape else None,
        "properties": properties,
    }


@app.get("/api/alerts")
def read_alerts(session: DatabaseSession) -> JSONResponse:
    last_synced_at = session.scalar(select(FeedStatus.last_synced_at))
    return JSONResponse(
        {
            "type": "FeatureCollection",
            "last_synced_at": last_synced_at.isoformat() if last_synced_at else None,
            "features": [to_feature(row) for row in session.execute(ALERTS_WITH_SHAPES)],
        },
        media_type="application/geo+json",
        headers={"Cache-Control": f"public, max-age={CACHE_SECONDS}"},
    )


@app.get("/api/health")
def read_health(session: DatabaseSession) -> dict[str, str]:
    session.execute(select(1))
    return {"status": "ok"}
