import os

from sqlalchemy import URL, Engine, create_engine

CONNECT_TIMEOUT_SECONDS = 10


def database_url() -> URL:
    return URL.create(
        drivername="postgresql+psycopg",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.environ["POSTGRES_HOST"],
        database=os.environ["POSTGRES_DB"],
    )


def create_db_engine(statement_timeout_seconds: int = 0) -> Engine:
    return create_engine(
        database_url(),
        pool_pre_ping=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "options": f"-c statement_timeout={statement_timeout_seconds}s",
        },
    )
