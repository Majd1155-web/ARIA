"""
main.py
-------
ARIA Backend — application entry point.
Wires together config, database, middleware, and routers.
Business logic lives in routers/ and services/.
"""

import uuid
import traceback
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import settings
from core.database import create_tables, test_connection
from core.errors import (
    ARIAException,
    aria_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
)
from routers import interview, transcribe, apps



# ── CORS ────────────────────────────────────────────────────
def get_allowed_origins() -> list[str]:
    """
    Returns allowed CORS origins based on environment.
    Development: all localhost ports.
    Production: only the configured frontend URL.
    """
    if settings.is_development():
        print(f"[cors] Mode: DEVELOPMENT — localhost origins allowed")
        return [
            "http://localhost:3000",
            "http://localhost:3001",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:5173",
        ]
    else:
        print(f"[cors] Mode: PRODUCTION — locked to: {settings.frontend_url}")
        return [settings.frontend_url]


# ── ENVIRONMENT VALIDATOR ───────────────────────────────────
def validate_environment():
    """
    Checks all required environment variables at startup.
    Soft warning in development, hard stop in production.
    """
    errors = []

    if not settings.anthropic_api_key:
        errors.append("ANTHROPIC_API_KEY is missing")
    elif not settings.anthropic_api_key.startswith("sk-ant-"):
        errors.append("ANTHROPIC_API_KEY looks invalid")

    if not settings.database_url:
        errors.append("DATABASE_URL is missing")

    if settings.is_production():
        if "change_this" in settings.secret_key:
            errors.append("SECRET_KEY must be changed for production")
        if "localhost" in settings.frontend_url:
            errors.append("FRONTEND_URL must be a production domain")
        if settings.debug:
            errors.append("DEBUG should be False in production")

    if errors:
        print("\n[config] ✗ Environment validation failed:")
        for err in errors:
            print(f"         ✗ {err}")
        if settings.is_production():
            raise RuntimeError("Fix environment errors before starting.")
        else:
            print("[config] ⚠ Development mode — continuing with warnings\n")
    else:
        print(f"[config] ✓ Environment validated successfully")


# ── LIFESPAN ────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup and shutdown sequence.
    """
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    print(f"  {settings.app_name} v{settings.app_version}")
    print(f"  Environment: {settings.environment.upper()}")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    validate_environment()

    connected = test_connection()
    if not connected:
        print("[startup] WARNING: Database unreachable.")

    create_tables()

    origins = get_allowed_origins()
    print(f"[cors] Allowed origins: {origins}")
    print(f"[startup] ARIA is ready.")
    print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    yield

    print(f"[shutdown] ARIA stopped cleanly.")


# ── APPLICATION ─────────────────────────────────────────────
app = FastAPI(
    title       = settings.app_name,
    version     = settings.app_version,
    description = "ARIA — Adaptive Reality Intelligence Architect API",
    lifespan    = lifespan,
    docs_url    = "/docs"  if settings.is_development() else None,
    redoc_url   = "/redoc" if settings.is_development() else None,
)


# ── CORS MIDDLEWARE ─────────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins     = get_allowed_origins(),
    allow_credentials = True,
    allow_methods     = ["GET", "POST", "PUT", "PATCH",
                         "DELETE", "OPTIONS"],
    allow_headers     = [
        "Content-Type", "Authorization",
        "Accept", "Origin", "X-Requested-With",
    ],
    max_age = 600,
)


# ── REQUEST ID MIDDLEWARE ───────────────────────────────────
@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    """
    Assigns a unique ID to every request.
    Stored in request.state.request_id so error handlers
    can include it in responses for tracing.
    """
    request.state.request_id = str(uuid.uuid4())
    response = await call_next(request)
    # expose request ID in response header for debugging
    response.headers["X-Request-ID"] = request.state.request_id
    return response


# ── CORS HEADER SAFETY MIDDLEWARE ───────────────────────────
@app.middleware("http")
async def cors_safety_middleware(request: Request, call_next):
    """
    Ensures CORS headers are present on every response,
    including error responses where FastAPI might not add them.
    Prevents confusing 'CORS error' messages in the browser
    when the real problem is a 500 crash.
    """
    try:
        response = await call_next(request)
    except Exception as e:
        print(f"[error] Unhandled: {e}")
        print(traceback.format_exc())
        response = JSONResponse(
            content={"error": "INTERNAL_ERROR",
                     "message": "An unexpected error occurred."},
            status_code=500
        )

    origin  = request.headers.get("origin", "")
    allowed = get_allowed_origins()

    if origin in allowed or settings.is_development():
        response.headers["Access-Control-Allow-Origin"] = origin or "*"

    response.headers["Access-Control-Allow-Methods"] = (
        "GET, POST, PUT, PATCH, DELETE, OPTIONS")
    response.headers["Access-Control-Allow-Headers"] = (
        "Content-Type, Authorization, Accept, Origin, X-Requested-With")

    return response


# ── EXCEPTION HANDLERS ──────────────────────────────────────
# These are called automatically by FastAPI when the matching
# exception type is raised anywhere in a router or service.
app.add_exception_handler(ARIAException,    aria_exception_handler)
app.add_exception_handler(HTTPException,    http_exception_handler)
app.add_exception_handler(Exception,        unhandled_exception_handler)


# ── ROUTERS ─────────────────────────────────────────────────
app.include_router(interview.router)
app.include_router(transcribe.router)
app.include_router(apps.router)

# Future routers — uncomment as each phase is built:
# from routers import apps, auth, generate, refine
# app.include_router(auth.router)
# app.include_router(generate.router)
# app.include_router(refine.router)


# ── HEALTH ENDPOINTS ────────────────────────────────────────
@app.get("/", tags=["Health"])
async def root():
    """Basic health check — confirms the service is running."""
    response = {
        "status":  "running",
        "app":     settings.app_name,
        "version": settings.app_version,
    }
    if settings.is_development():
        response["environment"] = settings.environment
        response["docs"]        = "/docs"
    return response


@app.get("/health", tags=["Health"])
async def health_check():
    """
    Detailed health check — database and Whisper model status.
    Returns 200 if healthy, 503 if any critical service is down.
    """
    from core.database          import test_connection
    from services.whisper_service import get_model_info

    db_ok      = test_connection()
    model_info = get_model_info()

    if db_ok:
        return {
            "status":   "healthy",
            "database": "connected",
            "whisper":  model_info,
        }

    return JSONResponse(
        content={
            "status":   "unhealthy",
            "database": "unreachable",
            "whisper":  model_info,
        },
        status_code=503
    )