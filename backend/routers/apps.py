"""
routers/apps.py
---------------
HTTP endpoints for retrieving and managing generated apps.

Endpoints:
  GET    /apps              — list all generated apps (most recent first)
  GET    /apps/{app_id}     — retrieve a single app with full files and spec
  DELETE /apps/{app_id}     — soft-delete an app (sets is_active=False)
"""

import traceback

from fastapi        import APIRouter, HTTPException
from sqlalchemy.orm import Session

from core.database  import SessionLocal
from core.errors    import ARIAException
from core.security  import validate_session_id
from models.app_models import ARIAApp, InterviewSession

router = APIRouter(prefix="/apps", tags=["Apps"])


# ── HELPERS ──────────────────────────────────────────────────

def _get_app(db: Session, app_id: str) -> ARIAApp:
    """
    Fetches an active ARIAApp by ID within an existing DB session.

    Args:
        db:     active SQLAlchemy session
        app_id: UUID string from request path

    Returns:
        ARIAApp ORM object (still bound to db session)

    Raises:
        HTTPException 400: app_id is not a valid UUID format
        HTTPException 404: app does not exist or has been deleted
    """
    # validate UUID format before hitting the database
    if not validate_session_id(app_id):
        raise HTTPException(
            status_code = 400,
            detail      = f"Invalid app ID format: {app_id}"
        )

    app = (
        db.query(ARIAApp)
        .filter(
            ARIAApp.id        == app_id,
            ARIAApp.is_active == True,   # exclude soft-deleted apps
        )
        .first()
    )

    if not app:
        raise HTTPException(
            status_code = 404,
            detail      = f"App not found: {app_id}"
        )

    return app


def _serialize_app_summary(app: ARIAApp) -> dict:
    """
    Returns a lightweight summary of an app for the list view.
    Does NOT include the full files array — that would be too large
    to return for every app in the list.

    Args:
        app: ARIAApp ORM object

    Returns:
        dict safe to serialize to JSON
    """
    return {
        "app_id":      app.id,
        "app_name":    app.app_name,
        "description": app.description,
        "language":    app.language or "en",
        "version":     app.version,
        "file_count":  len(app.files) if app.files else 0,
        "created_at":  app.created_at.isoformat() if app.created_at else None,
        "updated_at":  app.updated_at.isoformat() if app.updated_at else None,
    }


def _serialize_app_full(app: ARIAApp) -> dict:
    """
    Returns the full app including spec and all generated files.
    Used by the single-app retrieval endpoint.

    Args:
        app: ARIAApp ORM object

    Returns:
        dict safe to serialize to JSON
    """
    return {
        "app_id":      app.id,
        "app_name":    app.app_name,
        "description": app.description,
        "language":    app.language or "en",
        "version":     app.version,
        "spec":        app.spec,
        "files":       app.files or [],
        "file_count":  len(app.files) if app.files else 0,
        "created_at":  app.created_at.isoformat() if app.created_at else None,
        "updated_at":  app.updated_at.isoformat() if app.updated_at else None,
    }


# ── ROUTES ───────────────────────────────────────────────────

@router.get("")
async def list_apps(limit: int = 20):
    """
    Returns a paginated list of all active generated apps,
    ordered by most recently created first.

    Does NOT return file contents — only summary metadata.
    Use GET /apps/{app_id} to retrieve the full app with files.

    Args:
        limit: maximum number of apps to return (capped at 100)

    Returns:
        dict with apps list and total count
    """
    try:
        # cap at 100 to prevent accidentally huge responses
        limit = min(limit, 100)

        db = SessionLocal()
        try:
            apps = (
                db.query(ARIAApp)
                .filter(ARIAApp.is_active == True)
                .order_by(ARIAApp.created_at.desc())
                .limit(limit)
                .all()
            )
            result = [_serialize_app_summary(a) for a in apps]
        finally:
            db.close()

        print(f"[apps/list] Returning {len(result)} apps")
        return {"apps": result, "count": len(result)}

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{app_id}")
async def get_app(app_id: str):
    """
    Returns a single generated app with its full spec and all files.

    This is the endpoint the frontend calls when the user clicks
    on a previously generated app to view or re-download it.

    Args:
        app_id: UUID of the app to retrieve

    Returns:
        Full app dict including spec and files array
    """
    try:
        db = SessionLocal()
        try:
            app    = _get_app(db, app_id)
            result = _serialize_app_full(app)
        finally:
            db.close()

        print(f"[apps/get] Retrieved: {result['app_name']} ({app_id[:8]})")
        return result

    except HTTPException:
        raise
    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{app_id}")
async def delete_app(app_id: str):
    """
    Soft-deletes a generated app by setting is_active=False.

    The app record and files remain in the database — they are
    simply hidden from all list and retrieval endpoints. This
    preserves data for analytics and potential recovery.

    Args:
        app_id: UUID of the app to delete

    Returns:
        Confirmation dict with the deleted app's ID and name
    """
    try:
        db = SessionLocal()
        try:
            app          = _get_app(db, app_id)
            app_name     = app.app_name      # read before closing
            app.is_active = False
            db.commit()
        finally:
            db.close()

        print(f"[apps/delete] Soft-deleted: {app_name} ({app_id[:8]})")
        return {
            "deleted":  True,
            "app_id":   app_id,
            "app_name": app_name,
        }

    except HTTPException:
        raise
    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))