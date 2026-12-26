from datetime import datetime

from geoalchemy2 import Geometry, WKBElement
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, MetaData
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map = {datetime: DateTime(timezone=True)}


class AlertRecord(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str]
    message_type: Mapped[str]
    event: Mapped[str]
    headline: Mapped[str | None]
    description: Mapped[str | None]
    instruction: Mapped[str | None]
    area_desc: Mapped[str]
    sender_name: Mapped[str]
    severity: Mapped[str]
    urgency: Mapped[str]
    certainty: Mapped[str]
    sent: Mapped[datetime]
    effective: Mapped[datetime]
    onset: Mapped[datetime | None]
    expires: Mapped[datetime]
    ends: Mapped[datetime | None]
    geometry: Mapped[WKBElement | None] = mapped_column(
        Geometry(srid=4326, spatial_index=False),
    )

    zones: Mapped[list["AlertZone"]] = relationship(
        back_populates="alert",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class AlertZone(Base):
    __tablename__ = "alert_zones"
    __table_args__ = (Index("ix_alert_zones_kind_code", "kind", "code"),)

    alert_id: Mapped[str] = mapped_column(
        ForeignKey("alerts.id", ondelete="CASCADE"),
        primary_key=True,
    )
    kind: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)

    alert: Mapped[AlertRecord] = relationship(back_populates="zones")


class Zone(Base):
    __tablename__ = "zones"

    kind: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    geometry: Mapped[WKBElement] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False),
    )
    simplified: Mapped[WKBElement] = mapped_column(
        Geometry("MULTIPOLYGON", srid=4326, spatial_index=False),
    )


class FeedStatus(Base):
    __tablename__ = "feed_status"
    __table_args__ = (CheckConstraint("id = 1", name="single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False, default=1)
    last_synced_at: Mapped[datetime]
