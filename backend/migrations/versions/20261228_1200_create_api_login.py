"""create api login

Revision ID: c47a1e9d3b60
Revises: 5b1f0c7a92de
Create Date: 2026-12-28 12:00:00
"""

import os

import sqlalchemy as sa
from alembic import op

revision = 'c47a1e9d3b60'
down_revision = '5b1f0c7a92de'
branch_labels = None
depends_on = None


def upgrade() -> None:
    password = os.environ.get("API_DB_PASSWORD")
    if not password:
        raise RuntimeError("Set API_DB_PASSWORD in .env before running this migration")

    # CREATE ROLE cannot take the password as a parameter, so it goes through
    # a setting that lasts for this transaction and is quoted by format().
    op.execute(
        sa.text("SELECT set_config('caelum.api_password', :password, true)")
        .bindparams(password=password)
    )
    # Roles outlive the database, so this one may already exist. A Postgres
    # error here would repeat the statement, password included, so only its
    # SQLSTATE is passed on.
    op.execute("""
        DO $$
        BEGIN
            EXECUTE format(
                '%s ROLE caelum_api LOGIN PASSWORD %L',
                CASE WHEN EXISTS (SELECT FROM pg_roles WHERE rolname = 'caelum_api')
                    THEN 'ALTER' ELSE 'CREATE' END,
                current_setting('caelum.api_password')
            );
        EXCEPTION WHEN query_canceled OR OTHERS THEN
            RAISE EXCEPTION 'Could not set up the caelum_api login (SQLSTATE %)', SQLSTATE;
        END
        $$
    """)
    op.execute("GRANT SELECT ON alerts, alert_zones, zones, feed_status TO caelum_api")


def downgrade() -> None:
    op.execute("REVOKE ALL ON alerts, alert_zones, zones, feed_status FROM caelum_api")
    op.execute("DROP ROLE caelum_api")
