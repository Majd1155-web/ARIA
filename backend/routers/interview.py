"""
routers/interview.py
--------------------
HTTP endpoints for ARIA's interview and code generation pipeline.

Endpoints:
  POST /interview/session            — create empty session
  GET  /interview/session/{id}       — get session state
  GET  /interview/sessions           — list recent sessions
  POST /interview/start              — start interview with voice
  POST /interview/start-text         — start interview with text
  POST /interview/continue/{id}      — continue interview with voice
  POST /interview/continue-text/{id} — continue interview with text
  POST /interview/generate/{id}      — generate app from interview
"""

import uuid
import traceback

from fastapi           import APIRouter, UploadFile, File, HTTPException
from sqlalchemy.orm    import Session

from core.database  import SessionLocal
from core.security  import sanitize_text_input, validate_session_id
from core.errors    import (
    ARIAException,
    SessionNotFoundError,
    SessionIncompleteError,
    InvalidSessionIDError,
    TranscriptionError,
    GenerationError,
)
from models.app_models         import InterviewSession, ARIAApp
from services.whisper_service  import transcribe_audio
from services.claude_service   import run_interview_turn, generate_app_code
from schemas.interview         import TextInputRequest
from utils.helpers             import (
    get_language_info,
    normalize_language_code,
)
from datetime import datetime, timedelta, timezone

router = APIRouter(prefix="/interview", tags=["Interview"])

# maximum user turns allowed per interview
MAX_TURNS = 3


# ── HELPERS ─────────────────────────────────────────────────

def _get_session(db: Session, session_id: str) -> InterviewSession:
    """
    Fetches an InterviewSession within an existing DB session.
    Raises proper ARIA errors if not found or ID is invalid.
    Caller is responsible for opening and closing the DB session.

    Args:
        db:         active SQLAlchemy session
        session_id: UUID string from request path

    Returns:
        InterviewSession ORM object (still bound to db session)

    Raises:
        InvalidSessionIDError: session_id is not a valid UUID
        SessionNotFoundError:  session does not exist
    """
    if not validate_session_id(session_id):
        raise InvalidSessionIDError(session_id)

    sess = db.query(InterviewSession).filter(
        InterviewSession.id == session_id
    ).first()

    if not sess:
        raise SessionNotFoundError(session_id)

    return sess


def _get_session_or_404(session_id: str) -> InterviewSession:
    """
    Convenience wrapper — opens its own DB session, fetches
    the session, closes DB, returns a detached object.
    Use only for read-only operations.
    """
    db   = SessionLocal()
    try:
        sess = _get_session(db, session_id)
        # expunge so we can use the object after db.close()
        db.expunge(sess)
        return sess
    finally:
        db.close()


def _count_user_turns(messages: list) -> int:
    """
    Counts how many turns the user has taken in a conversation.
    Used to enforce the MAX_TURNS limit.
    """
    return sum(1 for m in messages if m.get("role") == "user")


def _build_lang_info(lang_code: str) -> dict:
    """
    Builds the language_info dict for API responses.
    """
    info = get_language_info(lang_code)
    return {
        "name":   info["name"],
        "native": info["native"],
        "rtl":    info["rtl"],
        "flag":   info["flag"],
    }


# ── SESSION MANAGEMENT ROUTES ────────────────────────────────

@router.post("/session")
async def create_session():
    """
    Creates a new empty interview session.
    Used when the frontend wants to pre-create a session
    before the user starts speaking or typing.
    """
    try:
        session_id = str(uuid.uuid4())
        db         = SessionLocal()
        try:
            db.add(InterviewSession(
                id        = session_id,
                messages  = [],
                completed = False,
                language  = "en",
            ))
            db.commit()
        finally:
            db.close()

        print(f"[interview/session] Created {session_id[:8]}")
        return {"session_id": session_id, "status": "created", "completed": False}

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/session/{session_id}")
async def get_session(session_id: str):
    """
    Retrieves current state of an interview session.
    Used by the frontend to restore state after a page refresh.
    """
    sess = _get_session_or_404(session_id)
    lang = sess.language or "en"

    return {
        "session_id":    sess.id,
        "messages":      sess.messages or [],
        "completed":     sess.completed,
        "language":      lang,
        "language_info": _build_lang_info(lang),
        "spec":          sess.spec,
        "turn_count":    _count_user_turns(sess.messages or []),
        "turns_remaining": max(0, MAX_TURNS - _count_user_turns(sess.messages or [])),
        "created_at":    sess.created_at.isoformat() if sess.created_at else None,
    }


@router.get("/sessions")
async def list_sessions(limit: int = 10):
    """
    Lists the most recent interview sessions.
    Used by the dashboard to show session history.
    """
    try:
        limit = min(limit, 50)
        db    = SessionLocal()
        try:
            sessions = (
                db.query(InterviewSession)
                .order_by(InterviewSession.created_at.desc())
                .limit(limit)
                .all()
            )
            result = [
                {
                    "session_id": s.id,
                    "completed":  s.completed,
                    "language":   s.language or "en",
                    "app_name":   s.spec.get("app_name") if s.spec else None,
                    "turn_count": _count_user_turns(s.messages or []),
                    "created_at": s.created_at.isoformat() if s.created_at else None,
                }
                for s in sessions
            ]
        finally:
            db.close()

        return {"sessions": result, "count": len(result)}

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@router.delete("/sessions/cleanup")
async def cleanup_old_sessions(days_old: int = 7):
    """
    Deletes incomplete sessions older than the specified days.
    Keeps all completed sessions permanently.
    Prevents database bloat from abandoned interviews.

    Args:
        days_old: delete incomplete sessions older than this (default 7)

    Returns:
        dict with count of deleted sessions
    """
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days_old)
        db     = SessionLocal()
        try:
            deleted = (
                db.query(InterviewSession)
                .filter(
                    InterviewSession.completed == False,
                    InterviewSession.created_at < cutoff,
                )
                .delete(synchronize_session=False)
            )
            db.commit()
        finally:
            db.close()

        print(f"[interview/cleanup] Deleted {deleted} old sessions")
        return {"deleted": deleted, "cutoff_days": days_old}

    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# ── INTERVIEW ROUTES ─────────────────────────────────────────

@router.post("/start")
async def start_interview(audio: UploadFile = File(...)):
    """
    Starts a new ARIA interview from a voice recording.

    Flow:
    1. Read and transcribe audio with Whisper
    2. Send transcription to Claude as first turn
    3. Save new session to database
    4. Return Claude's response or completed spec
    """
    try:
        contents      = await audio.read()
        transcription = await transcribe_audio(contents)
        text          = sanitize_text_input(transcription["text"])
        lang          = normalize_language_code(
                            transcription.get("language", "en"))

        print(f"[interview/start] lang={lang} "
              f"confidence={transcription.get('confidence')} "
              f"text={text[:80]}")

        result     = await run_interview_turn([], text)
        session_id = str(uuid.uuid4())

        db = SessionLocal()
        try:
            db.add(InterviewSession(
                id        = session_id,
                messages  = result["messages"],
                language  = lang,
                completed = result["done"],
                spec      = result.get("spec"),
            ))
            db.commit()
        finally:
            db.close()

        return {
            "session_id":    session_id,
            "transcribed":   text,
            "language":      lang,
            "language_info": _build_lang_info(lang),
            "done":          result["done"],
            "reply":         result.get("reply"),
            "spec":          result.get("spec"),
        }

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/start-text")
async def start_interview_text(data: TextInputRequest):
    """
    Starts a new ARIA interview from typed text.
    Skips transcription — sends text directly to Claude.
    """
    try:
        text = sanitize_text_input(data.text)
        print(f"[interview/start-text] text={text[:80]}")

        result     = await run_interview_turn([], text)
        session_id = str(uuid.uuid4())

        # detect language from Claude's response if possible
        # default to English for text input
        lang = "en"
        if result.get("spec"):
            lang = result["spec"].get("language", "en")

        db = SessionLocal()
        try:
            db.add(InterviewSession(
                id        = session_id,
                messages  = result["messages"],
                language  = lang,
                completed = result["done"],
                spec      = result.get("spec"),
            ))
            db.commit()
        finally:
            db.close()

        return {
            "session_id":    session_id,
            "transcribed":   text,
            "language":      lang,
            "language_info": _build_lang_info(lang),
            "done":          result["done"],
            "reply":         result.get("reply"),
            "spec":          result.get("spec"),
        }

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/continue/{session_id}")
async def continue_interview(
    session_id: str,
    audio: UploadFile = File(...)
):
    """
    Continues an existing interview session with a voice answer.
    Validates turn count before processing.
    """
    try:
        contents      = await audio.read()
        transcription = await transcribe_audio(contents)
        text          = sanitize_text_input(transcription["text"])

        print(f"[interview/continue] session={session_id[:8]} text={text[:80]}")

        # atomic read-update-commit in single DB session
        db = SessionLocal()
        try:
            sess = _get_session(db, session_id)

            # validate turn count
            turns = _count_user_turns(sess.messages or [])
            if turns >= MAX_TURNS:
                print(f"[interview/continue] Turn limit reached for {session_id[:8]}")

            result = await run_interview_turn(
                (sess.messages or []).copy(), text
            )

            # update language if more confident detection now
            new_lang = normalize_language_code(
                transcription.get("language", sess.language or "en"))

            sess.messages  = result["messages"]
            sess.completed = result["done"]
            sess.language  = new_lang
            if result["done"]:
                sess.spec = result.get("spec")

            db.commit()
            lang = new_lang

        finally:
            db.close()

        return {
            "session_id":    session_id,
            "transcribed":   text,
            "language":      lang,
            "language_info": _build_lang_info(lang),
            "done":          result["done"],
            "reply":         result.get("reply"),
            "spec":          result.get("spec"),
        }

    except ARIAException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/continue-text/{session_id}")
async def continue_interview_text(
    session_id: str,
    data: TextInputRequest
):
    """
    Continues an existing interview session with typed text.
    Same flow as /continue but skips transcription.
    """
    try:
        text = sanitize_text_input(data.text)
        print(f"[interview/continue-text] session={session_id[:8]} text={text[:80]}")

        db = SessionLocal()
        try:
            sess = _get_session(db, session_id)

            result = await run_interview_turn(
                (sess.messages or []).copy(), text
            )

            sess.messages  = result["messages"]
            sess.completed = result["done"]
            if result["done"] and result.get("spec"):
                sess.spec     = result["spec"]
                sess.language = result["spec"].get("language", sess.language or "en")

            db.commit()
            lang = sess.language or "en"

        finally:
            db.close()

        return {
            "session_id":    session_id,
            "transcribed":   text,
            "language":      lang,
            "language_info": _build_lang_info(lang),
            "done":          result["done"],
            "reply":         result.get("reply"),
            "spec":          result.get("spec"),
        }

    except ARIAException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/generate/{session_id}")
async def generate(session_id: str):
    """
    Triggers code generation from a completed interview session.

    Flow:
    1. Load completed session and extract spec
    2. Send spec to Claude for full app generation
    3. Save generated app to database
    4. Return files and spec to frontend
    """
    try:
        db = SessionLocal()
        try:
            sess = _get_session(db, session_id)

            if not sess.spec:
                raise SessionIncompleteError(session_id)

            # read everything before any async calls
            spec     = dict(sess.spec)
            language = sess.language or "en"

        finally:
            db.close()

        print(f"[interview/generate] Generating: {spec.get('app_name')}")

        result = await generate_app_code(spec)

        # save generated app
        db2 = SessionLocal()
        try:
            app = ARIAApp(
                app_name    = spec.get("app_name", "My App"),
                description = spec.get("description", ""),
                spec        = spec,
                files       = result["files"],
                language    = language,
            )
            db2.add(app)
            db2.commit()
            app_id = app.id
        finally:
            db2.close()

        print(f"[interview/generate] ✓ App ID: {app_id}")

        return {
            "app_id": app_id,
            "files":  result["files"],
            "spec":   spec,
        }

    except ARIAException:
        raise
    except Exception as e:
        traceback.print_exc()
        raise GenerationError(str(e))