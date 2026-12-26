"""add zone boundaries

Revision ID: 5b1f0c7a92de
Revises: d9e936df4ae1
Create Date: 2026-12-26 23:00:00
"""

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geometry

revision = '5b1f0c7a92de'
down_revision = 'd9e936df4ae1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('zones',
        sa.Column('kind', sa.String(), nullable=False),
        sa.Column('code', sa.String(), nullable=False),
        sa.Column('name', sa.String(), nullable=False),
        sa.Column('geometry', Geometry('MULTIPOLYGON', srid=4326, spatial_index=False), nullable=False),
        sa.Column('simplified', Geometry('MULTIPOLYGON', srid=4326, spatial_index=False), nullable=False),
        sa.PrimaryKeyConstraint('kind', 'code', name=op.f('pk_zones'))
    )
    op.execute("GRANT SELECT ON zones TO caelum_app")

    # Fire zones share their codes with forecast zones, so existing rows are
    # guessed here and corrected by the poller's next round.
    op.drop_index('ix_alert_zones_ugc', table_name='alert_zones')
    op.alter_column('alert_zones', 'ugc', new_column_name='code')
    op.add_column('alert_zones', sa.Column('kind', sa.String(), nullable=True))
    op.execute("""
        UPDATE alert_zones
        SET kind = CASE WHEN substr(code, 3, 1) = 'C' THEN 'county' ELSE 'forecast' END
    """)
    op.alter_column('alert_zones', 'kind', nullable=False)
    op.drop_constraint('pk_alert_zones', 'alert_zones')
    op.create_primary_key('pk_alert_zones', 'alert_zones', ['alert_id', 'kind', 'code'])
    op.create_index('ix_alert_zones_kind_code', 'alert_zones', ['kind', 'code'])


def downgrade() -> None:
    op.drop_index('ix_alert_zones_kind_code', table_name='alert_zones')
    op.drop_constraint('pk_alert_zones', 'alert_zones')
    op.execute("""
        DELETE FROM alert_zones a USING alert_zones b
        WHERE a.alert_id = b.alert_id AND a.code = b.code AND a.kind > b.kind
    """)
    op.drop_column('alert_zones', 'kind')
    op.alter_column('alert_zones', 'code', new_column_name='ugc')
    op.create_primary_key('pk_alert_zones', 'alert_zones', ['alert_id', 'ugc'])
    op.create_index('ix_alert_zones_ugc', 'alert_zones', ['ugc'])
    op.drop_table('zones')
