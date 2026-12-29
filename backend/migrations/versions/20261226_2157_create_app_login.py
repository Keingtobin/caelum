"""create app login

Revision ID: 98dbb54c3037
Revises: d9e4ab9bbb58
Create Date: 2026-12-26 21:57:41.792708
"""

import os

import sqlalchemy as sa
from alembic import op

revision = '98dbb54c3037'
down_revision = 'd9e4ab9bbb58'
branch_labels = None
depends_on = None


def upgrade() -> None:
    password = os.environ.get("APP_DB_PASSWORD")
    if not password:
        raise RuntimeError("Set APP_DB_PASSWORD in .env before running this migration")

    # CREATE ROLE cannot take the password as a parameter, so it goes through
    # a setting that lasts for this transaction and is quoted by format().
    op.execute(
        sa.text("SELECT set_config('caelum.app_password', :password, true)")
        .bindparams(password=password)
    )
    # Roles outlive the database, so this one may already exist. A Postgres
    # error here would repeat the statement, password included, so only its
    # SQLSTATE is passed on.
    op.execute("""
        DO $$
        BEGIN
            EXECUTE format(
                '%s ROLE caelum_app LOGIN PASSWORD %L',
                CASE WHEN EXISTS (SELECT FROM pg_roles WHERE rolname = 'caelum_app')
                    THEN 'ALTER' ELSE 'CREATE' END,
                current_setting('caelum.app_password')
            );
        EXCEPTION WHEN query_canceled OR OTHERS THEN
            RAISE EXCEPTION 'Could not set up the caelum_app login (SQLSTATE %)', SQLSTATE;
        END
        $$
    """)
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON alerts, alert_zones TO caelum_app")


def downgrade() -> None:
    op.execute("REVOKE ALL ON alerts, alert_zones FROM caelum_app")
    op.execute("DROP ROLE caelum_app")
