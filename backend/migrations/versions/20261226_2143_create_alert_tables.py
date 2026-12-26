"""create alert tables

Revision ID: d9e4ab9bbb58
Revises: 
Create Date: 2026-12-26 21:43:43.801567
"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision = 'd9e4ab9bbb58'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.create_table('alerts',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('message_type', sa.String(), nullable=False),
        sa.Column('event', sa.String(), nullable=False),
        sa.Column('headline', sa.String(), nullable=True),
        sa.Column('description', sa.String(), nullable=True),
        sa.Column('instruction', sa.String(), nullable=True),
        sa.Column('area_desc', sa.String(), nullable=False),
        sa.Column('sender_name', sa.String(), nullable=False),
        sa.Column('severity', sa.String(), nullable=False),
        sa.Column('urgency', sa.String(), nullable=False),
        sa.Column('certainty', sa.String(), nullable=False),
        sa.Column('sent', sa.DateTime(timezone=True), nullable=False),
        sa.Column('effective', sa.DateTime(timezone=True), nullable=False),
        sa.Column('onset', sa.DateTime(timezone=True), nullable=True),
        sa.Column('expires', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ends', sa.DateTime(timezone=True), nullable=True),
        sa.Column('geometry', Geometry(srid=4326, dimension=2, spatial_index=False, from_text='ST_GeomFromEWKT', name='geometry'), nullable=True),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_alerts'))
    )
    op.create_table('alert_zones',
        sa.Column('alert_id', sa.String(), nullable=False),
        sa.Column('ugc', sa.String(), nullable=False),
        sa.ForeignKeyConstraint(['alert_id'], ['alerts.id'], name=op.f('fk_alert_zones_alert_id_alerts'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('alert_id', 'ugc', name=op.f('pk_alert_zones'))
    )
    op.create_index(op.f('ix_alert_zones_ugc'), 'alert_zones', ['ugc'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_alert_zones_ugc'), table_name='alert_zones')
    op.drop_table('alert_zones')
    op.drop_table('alerts')
