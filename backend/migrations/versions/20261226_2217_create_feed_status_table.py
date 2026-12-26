"""create feed status table

Revision ID: d9e936df4ae1
Revises: 98dbb54c3037
Create Date: 2026-12-26 22:17:36.572004
"""

import sqlalchemy as sa
from alembic import op


revision = 'd9e936df4ae1'
down_revision = '98dbb54c3037'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('feed_status',
        sa.Column('id', sa.Integer(), autoincrement=False, nullable=False),
        sa.Column('last_synced_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint('id = 1', name=op.f('ck_feed_status_single_row')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_feed_status'))
    )
    op.execute("GRANT SELECT, INSERT, UPDATE ON feed_status TO caelum_app")


def downgrade() -> None:
    op.drop_table('feed_status')
