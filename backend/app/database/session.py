import time
from typing import Generator, Dict, Any
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool
from app.core.config import settings

# Construct engine based on database URL
db_url = settings.sync_database_url

if db_url.startswith("sqlite"):
    # SQLite configuration for lightweight/testing scenarios
    engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool if ":memory:" in db_url else None,
    )
else:
    # Production-grade PostgreSQL connection pooling
    engine = create_engine(
        db_url,
        pool_size=settings.DATABASE_POOL_SIZE,
        max_overflow=settings.DATABASE_MAX_OVERFLOW,
        pool_timeout=settings.DATABASE_POOL_TIMEOUT,
        pool_recycle=settings.DATABASE_POOL_RECYCLE,
        pool_pre_ping=True,  # Proactively test connection validity before checkout
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """Dependency generator that provides a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_connection() -> Dict[str, Any]:
    """
    Performs a real database connectivity probe using a SELECT 1 query.
    Returns status, latency in milliseconds, engine info, or explicit error details.
    Does NOT mock or fake connectivity.
    """
    start_time = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "status": "connected",
            "latency_ms": latency_ms,
            "engine": engine.name,
            "database": settings.POSTGRES_DB if not db_url.startswith("sqlite") else "sqlite",
            "error": None,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        return {
            "status": "disconnected",
            "latency_ms": latency_ms,
            "engine": engine.name,
            "database": settings.POSTGRES_DB if not db_url.startswith("sqlite") else "sqlite",
            "error": str(exc),
        }
