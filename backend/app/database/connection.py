"""Database connection and session management for Supabase PostgreSQL."""
import logging
from contextlib import contextmanager
from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import QueuePool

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
        poolclass=QueuePool,
        pool_size=5,
        max_overflow=10,
        pool_timeout=30,
        pool_recycle=300,
        pool_pre_ping=True,
        echo=settings.DEBUG,
        connect_args={
            "sslmode": "require",
            "connect_timeout": 30,
            "prepare_threshold": None,
        },
    )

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