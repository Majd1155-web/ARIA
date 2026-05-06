"""
routers/interview.py
--------------------
HTTP endpoints for ARIA's interview and code generation pipeline.
"""

import uuid
import traceback

from fastapi        import APIRouter, UploadFile, File, Form, HTTPException
from sqlalchemy.orm import Session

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
from models.app_models        import InterviewSession, ARIAApp
from services.whisper_service import transcribe_audio
from services.claude_service  import run_interview_turn, generate_app_code
from schemas.interview        import TextInputRequest
from utils.helpers            import get_language_info, normalize_language_code
from datetime import datetime, timedelta, timezone

router = APIRouter(prefix="/interview", tags=["Interview"])

MAX_TURNS = 3


# ── HELPERS ──────────────────────────────────────────────────

def _get_session(db: Session, session_id: str) -> InterviewSession:
    if not validate_session_id(session_id):
        raise InvalidSessionIDError(session_id)
    sess = db.query(InterviewSession).filter(
        InterviewSession.id == session_id
    ).first()
    if not sess:
        raise SessionNotFoundError(session_id)
    return sess


def _get_session_or_404(session_id: str) -> InterviewSession:
    db = SessionLocal()
    try:
        sess = _get_session(db, session_id)
        db.expunge(sess)
        return sess
    finally:
        db.close()


def _count_user_turns(messages: list) -> int:
    return sum(1 for m in messages if m.get("role") == "user")


def _build_lang_info(lang_code: str) -> dict:
    info = get_language_info(lang_code)
    return {
        "name":   info["name"],
        "native": info["native"],
        "rtl":    info["rtl"],
        "flag":   info["flag"],
    }


# ── SESSION MANAGEMENT ────────────────────────────────────────

@router.post("/session")
async def create_session():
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
    sess = _get_session_or_404(session_id)
    lang = sess.language or "en"
    return {
        "session_id":      sess.id,
        "messages":        sess.messages or [],
        "completed":       sess.completed,
        "language":        lang,
        "language_info":   _build_lang_info(lang),
        "spec":            sess.spec,
        "turn_count":      _count_user_turns(sess.messages or []),
        "turns_remaining": max(0, MAX_TURNS - _count_user_turns(sess.messages or [])),
        "created_at":      sess.created_at.isoformat() if sess.created_at else None,
    }


@router.get("/sessions")
async def list_sessions(limit: int = 10):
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


# ── INTERVIEW ROUTES ──────────────────────────────────────────

@router.post("/start")
async def start_interview(
    audio:    UploadFile = File(...),
    language: str        = Form(default="en"),
):
    """
    Starts a new ARIA interview from a voice recording.
    Language is provided explicitly by the user — no detection needed.
    """
    try:
        lang     = normalize_language_code(language)
        contents = await audio.read()

        print(f"[interview/start] lang={lang}")
        transcription = await transcribe_audio(contents, lang)
        text          = sanitize_text_input(transcription["text"])

        print(f"[interview/start] transcribed={text[:80]}")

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
        # extract a clean message from Anthropic API errors
        msg = str(e)
        if "401" in msg or "authentication_error" in msg:
            msg = "AI service authentication failed. Please check your API key."
        elif "429" in msg:
            msg = "AI service is rate limited. Please try again in a moment."
        elif "529" in msg or "overloaded" in msg:
            msg = "AI service is temporarily overloaded. Please try again."
        raise HTTPException(status_code=500, detail=msg)


@router.post("/start-text")
async def start_interview_text(data: TextInputRequest):
    """
    Starts a new ARIA interview from typed text.
    Language comes from the request body.
    """
    try:
        text = sanitize_text_input(data.text)
        lang = normalize_language_code(getattr(data, "language", "en") or "en")

        print(f"[interview/start-text] lang={lang} text={text[:80]}")

        result     = await run_interview_turn([], text)
        session_id = str(uuid.uuid4())

        # if spec was generated, trust its language field
        if result.get("spec"):
            lang = result["spec"].get("language", lang)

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
        # extract a clean message from Anthropic API errors
        msg = str(e)
        if "401" in msg or "authentication_error" in msg:
            msg = "AI service authentication failed. Please check your API key."
        elif "429" in msg:
            msg = "AI service is rate limited. Please try again in a moment."
        elif "529" in msg or "overloaded" in msg:
            msg = "AI service is temporarily overloaded. Please try again."
        raise HTTPException(status_code=500, detail=msg)


@router.post("/continue/{session_id}")
async def continue_interview(
    session_id: str,
    audio:      UploadFile = File(...),
    language:   str        = Form(default="en"),
):
    """
    Continues an existing interview session with a voice answer.
    Language stays locked to the user's original selection.
    """
    try:
        lang     = normalize_language_code(language)
        contents = await audio.read()

        print(f"[interview/continue] session={session_id[:8]} lang={lang}")
        transcription = await transcribe_audio(contents, lang)
        text          = sanitize_text_input(transcription["text"])

        db = SessionLocal()
        try:
            sess = _get_session(db, session_id)

            turns = _count_user_turns(sess.messages or [])
            if turns >= MAX_TURNS:
                print(f"[interview/continue] Turn limit reached for {session_id[:8]}")

            result = await run_interview_turn(
                (sess.messages or []).copy(), text
            )

            sess.messages  = result["messages"]
            sess.completed = result["done"]
            sess.language  = lang
            if result["done"]:
                sess.spec = result.get("spec")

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
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        # extract a clean message from Anthropic API errors
        msg = str(e)
        if "401" in msg or "authentication_error" in msg:
            msg = "AI service authentication failed. Please check your API key."
        elif "429" in msg:
            msg = "AI service is rate limited. Please try again in a moment."
        elif "529" in msg or "overloaded" in msg:
            msg = "AI service is temporarily overloaded. Please try again."
        raise HTTPException(status_code=500, detail=msg)


@router.post("/continue-text/{session_id}")
async def continue_interview_text(
    session_id: str,
    data:       TextInputRequest,
):
    """
    Continues an existing interview session with typed text.
    """
    try:
        text = sanitize_text_input(data.text)
        lang = normalize_language_code(getattr(data, "language", "en") or "en")

        print(f"[interview/continue-text] session={session_id[:8]} lang={lang} text={text[:80]}")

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
                lang          = result["spec"].get("language", lang)
            sess.language = lang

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
    except HTTPException:
        raise
    except Exception as e:
        traceback.print_exc()
        # extract a clean message from Anthropic API errors
        msg = str(e)
        if "401" in msg or "authentication_error" in msg:
            msg = "AI service authentication failed. Please check your API key."
        elif "429" in msg:
            msg = "AI service is rate limited. Please try again in a moment."
        elif "529" in msg or "overloaded" in msg:
            msg = "AI service is temporarily overloaded. Please try again."
        raise HTTPException(status_code=500, detail=msg)


@router.post("/generate/{session_id}")
async def generate(session_id: str):
    """
    Triggers code generation from a completed interview session.

    Flow:
    1. Load the completed session and validate its spec
    2. Generate all app files via Claude
    3. Save the generated app to the database
    4. Link the interview session back to the created app
       so the two records are permanently connected
    5. Return the app ID, files, and spec to the frontend

    The session → app link (step 4) is what makes retrieval
    possible later — without it the app exists but is orphaned.
    """
    try:
        # ── Step 1: load session ──────────────────────────────
        db = SessionLocal()
        try:
            sess = _get_session(db, session_id)

            if not sess.spec:
                raise SessionIncompleteError(session_id)

            # read all fields before closing db — async calls follow
            spec     = dict(sess.spec)
            language = sess.language or "en"
        finally:
            db.close()

        print(f"[interview/generate] Generating: {spec.get('app_name')}")

        # ── Step 2: generate all files via Claude ─────────────
        result = await generate_app_code(spec)

        # ── Step 3: save generated app to database ────────────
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
            db2.flush()      # assigns app.id without committing yet
            app_id = app.id  # capture ID before commit closes the object

            # ── Step 4: link session → app ────────────────────
            # Update the InterviewSession to point at the ARIAApp
            # that was generated from it. This creates the permanent
            # connection between conversation history and generated output.
            session_record = db2.query(InterviewSession).filter(
                InterviewSession.id == session_id
            ).first()

            if session_record:
                session_record.app_id = app_id

            db2.commit()
        finally:
            db2.close()

        print(f"[interview/generate] ✓ App saved: {app_id[:8]} | "
              f"Session linked: {session_id[:8]} → {app_id[:8]}")

        # ── Step 5: return to frontend ────────────────────────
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
    