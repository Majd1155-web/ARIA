"""
core/database.py
----------------
Database connection and session management for ARIA.

Supports two modes controlled by DB_TYPE in .env:
- "supabase" : PostgreSQL on Supabase — production
- "local"    : SQLite file — offline development

Features:
- Automatic engine selection based on DB_TYPE
- Connection health test at startup
- Graceful error messages if database is unreachable
- Session-per-request pattern for FastAPI
"""

from sqlalchemy import create_engine, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from typing import Generator

from core.config import settings


def _build_engine():
    """
    Builds the correct SQLAlchemy engine based on DB_TYPE.

    SQLite:   local file, no SSL, no pooling
    Supabase: PostgreSQL over SSL with connection pooling
    """
    db_type = settings.db_type.lower()

    if db_type == "local":
        sqlite_url = "sqlite:///./aria_local.db"
        print(f"[database] Mode: LOCAL SQLite → aria_local.db")
        return create_engine(
            sqlite_url,
            connect_args={"check_same_thread": False},
            echo=settings.debug,
        )
    else:
        print(f"[database] Mode: SUPABASE PostgreSQL")
        return create_engine(
            settings.database_url,
            connect_args={"sslmode": "require"},
            pool_pre_ping=True,   # verify connection before use
            pool_size=5,          # persistent connections in pool
            max_overflow=10,      # extra connections allowed under load
            pool_timeout=30,      # seconds to wait for a connection
            pool_recycle=1800,    # recycle connections every 30 minutes
            echo=settings.debug,
        )


def test_connection() -> bool:
    """
    Tests the database connection at application startup.

    Runs a simple SELECT 1 query — if it succeeds the database
    is reachable and accepting connections. If it fails, prints
    a clear error message explaining what to check.

    Returns:
        True if connection succeeded, False if it failed

    Called by:
        main.py lifespan function at startup
    """
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print(f"[database] ✓ Connection successful")
        return True
    except Exception as e:
        print(f"[database] ✗ Connection FAILED: {e}")
        print(f"[database] Check your DATABASE_URL and DB_TYPE in .env")
        return False


def create_tables():
    """
    Creates all database tables that don't already exist.
    Safe to run multiple times — never drops existing data.
    """
    # import all models so SQLAlchemy registers them
    from models.app_models import (          # noqa
        User, ARIAApp,
        InterviewSession, AppVersion
    )
    Base.metadata.create_all(bind=engine)
    print(f"[database] ✓ All tables verified")


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency — provides one DB session per request.
    Automatically rolls back on error and always closes the session.

    Usage:
        @router.get("/example")
        def example(db: Session = Depends(get_db)):
            return db.query(MyModel).all()
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ── Initialize engine and session factory ───────────────────
engine       = _build_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base         = declarative_base()