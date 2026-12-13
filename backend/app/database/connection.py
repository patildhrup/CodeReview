"""Database connection and session management for Supabase PostgreSQL."""
import logging
from contextlib import contextmanager
from typing import Generator, Optional
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool

from backend.app.core.config import get_settings
from backend.app.database.models import Base

logger = logging.getLogger(__name__)
settings = get_settings()


def _build_engine():
    """Build SQLAlchemy engine for Supabase PostgreSQL when configured."""
    raw_url = settings.DATABASE_URL or settings.SUPABASE_URL
    if not raw_url:
        logger.warning("DATABASE_URL / SUPABASE_URL is not set; database engine is not initialized.")
        return None

    if not (raw_url.startswith("postgresql://") or raw_url.startswith("postgres://") or raw_url.startswith("postgresql+psycopg://")):
        logger.warning(
            "SUPABASE_URL is not a PostgreSQL connection string (got %s...). "
            "Set DATABASE_URL=postgresql://... in backend/app/.env to enable SQLAlchemy.",
            raw_url[:16],
        )
        return None

    db_url = raw_url.replace("postgres://", "postgresql://", 1).replace("postgresql://", "postgresql+psycopg://", 1)
    eng = create_engine(
        db_url,
        poolclass=NullPool,
        echo=settings.DEBUG,
        connect_args={
            "sslmode": "require",
            "connect_timeout": 10,
        },
    )

    @event.listens_for(eng, "checkout")
    def ping_connection(dbapi_connection, connection_record, connection_proxy):
        """Ensure connection is alive before using from pool."""
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SELECT 1")
        except Exception:
            raise Exception("Database connection failed")
        finally:
            cursor.close()

    return eng


engine = _build_engine()

# Create session factory
SessionLocal = (
    sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
        expire_on_commit=False,
    )
    if engine is not None
    else None
)


def init_db() -> None:
    """Initialize database tables."""
    if engine is None:
        logger.warning("Skipping init_db() because SUPABASE_URL is not configured.")
        return
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency for FastAPI to get database session."""
    if SessionLocal is None:
        raise RuntimeError("Database is not configured. Set SUPABASE_URL in backend/app/.env.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def get_db_context() -> Generator[Session, None, None]:
    """Context manager for database session (for background tasks)."""
    if SessionLocal is None:
        raise RuntimeError("Database is not configured. Set SUPABASE_URL in backend/app/.env.")
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()