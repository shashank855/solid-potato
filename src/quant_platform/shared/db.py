"""Database engine and health-check helpers."""

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from quant_platform.shared.config import get_settings


def create_database_engine(database_url: str | None = None) -> Engine:
    """Create the SQLAlchemy engine with conservative connection pooling."""

    url = database_url or get_settings().database_url
    return create_engine(url, pool_pre_ping=True, pool_size=3, max_overflow=2)


def check_database(engine: Engine) -> bool:
    """Return whether a basic database query succeeds."""

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        return False
    return True
