"""
routers/interview.py
--------------------
HTTP endpoints for ARIA's interview and code generation pipeline.

Endpoints:
  POST /interview/start          — start interview with voice audio
  POST /interview/start-text     — start interview with typed text
  POST /interview/continue/{id}  — continue interview with voice
  POST /interview/continue-text/{id} — continue with typed text
  POST /interview/generate/{id}  — generate app from completed interview
"""

import uuid
from fastapi import APIRouter, UploadFile, File, HTTPException
from sqlalchemy import text

from core.database import SessionLocal
from core.security import sanitize_text_input, validate_session_id
from core.errors import (
    ARIAException,
    SessionNotFoundError,
    SessionIncompleteError,
    InvalidSessionIDError,
    TranscriptionError,
    GenerationError,
)
from models.app_models import InterviewSession, ARIAApp
from services.whisper_service import transcribe_audio
from services.claude_service import run_interview_turn, generate_app_code
from schemas.interview import TextInputRequest, InterviewResponse, GenerateResponse

router = APIRouter(prefix="/interview", tags=["Interview"])


# ── HELPER ──────────────────────────────────────────────────

def _get_session_or_404(session_id: str) -> InterviewSession:
    """
    Fetches an InterviewSession by ID.
    Raises proper ARIA errors instead of generic HTTPExceptions.
    """
    if not validate_session_id(session_id):
        raise InvalidSessionIDError(session_id)

    db   = SessionLocal()
    sess = db.query(InterviewSession).filter(
               InterviewSession.id == session_id).first()
    db.close()

    if not sess:
        raise SessionNotFoundError(session_id)

    return sess

# ── ROUTE 1 — start interview via voice ─────────────────────

@router.post("/start")
async def start_interview(audio: UploadFile = File(...)):
    """
    Starts a new ARIA interview from a voice recording.

    Flow:
    1. Read uploaded audio bytes
    2. Transcribe with Whisper (local or API)
    3. Send transcription to Claude as first interview message
    4. Save session to database
    5. Return Claude's first question or completed spec

    Args:
        audio: uploaded audio file (webm format from browser)

    Returns:
        InterviewResponse with session_id, transcription, and reply
    """
    try:
        contents      = await audio.read()
        transcription = await transcribe_audio(contents)
        text          = sanitize_text_input(transcription["text"])

        confidence = transcription.get("confidence", "unknown")
        print(f"[interview/start] Transcribed | confidence={confidence} | text={text[:100]}")

        result     = await run_interview_turn([], text)
        session_id = str(uuid.uuid4())

        db = SessionLocal()
        db.add(InterviewSession(
            id        = session_id,
            messages  = result["messages"],
            language  = transcription.get("language", "en"),
            completed = result["done"],
            spec      = result.get("spec"),
        ))
        db.commit()
        db.close()

        return {
            "session_id":  session_id,
            "transcribed": text,
            "language":    transcription.get("language", "en"),
            "done":        result["done"],
            "reply":       result.get("reply"),
            "spec":        result.get("spec"),
        }

    except ARIAException:
        # let our custom errors pass through to the global handler
        # which formats them correctly with error code + message
        raise

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# ── ROUTE 2 — start interview via text ──────────────────────

@router.post("/start-text")
async def start_interview_text(data: TextInputRequest):
    """
    Starts a new ARIA interview from typed text input.
    Identical flow to /start but skips Whisper transcription.
    Used when user types instead of speaking, or as fallback
    when microphone is unavailable.
    """
    try:
        text = sanitize_text_input(data.text)
        print(f"[interview/start-text] Input: {text[:100]}")

        result     = await run_interview_turn([], text)
        session_id = str(uuid.uuid4())

        db = SessionLocal()
        db.add(InterviewSession(
            id        = session_id,
            messages  = result["messages"],
            language  = "en",
            completed = result["done"],
            spec      = result.get("spec"),
        ))
        db.commit()
        db.close()

        return {
            "session_id":  session_id,
            "transcribed": text,
            "language":    "en",
            "done":        result["done"],
            "reply":       result.get("reply"),
            "spec":        result.get("spec"),
        }

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


# ── ROUTE 3 — continue interview via voice ──────────────────

@router.post("/continue/{session_id}")
async def continue_interview(session_id: str,
                              audio: UploadFile = File(...)):
    """
    Continues an existing interview session with a voice answer.
    Loads the existing conversation history, appends the new
    transcription, and gets Claude's next question or final spec.
    """
    try:
        session       = _get_session_or_404(session_id)
        contents      = await audio.read()
        transcription = await transcribe_audio(contents)
        text          = sanitize_text_input(transcription["text"])

        print(f"[interview/continue] Session {session_id[:8]}: {text[:100]}")

        result = await run_interview_turn(session.messages.copy(), text)

        db   = SessionLocal()
        sess = db.query(InterviewSession).filter(
                   InterviewSession.id == session_id).first()
        sess.messages  = result["messages"]
        sess.completed = result["done"]
        if result["done"]:
            sess.spec = result.get("spec")
        db.commit()
        db.close()

        return {
            "session_id":  session_id,
            "transcribed": text,
            "done":        result["done"],
            "reply":       result.get("reply"),
            "spec":        result.get("spec"),
        }

    except ARIAException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/continue-text/{session_id}")
async def continue_interview_text(session_id: str,
                                   data: TextInputRequest):
    """
    Continues an existing interview session with a typed answer.
    Same as /continue but skips transcription.
    """
    try:
        session = _get_session_or_404(session_id)
        text    = sanitize_text_input(data.text)

        print(f"[interview/continue-text] Session {session_id[:8]}: {text[:100]}")

        result = await run_interview_turn(session.messages.copy(), text)

        db   = SessionLocal()
        sess = db.query(InterviewSession).filter(
                   InterviewSession.id == session_id).first()
        sess.messages  = result["messages"]
        sess.completed = result["done"]
        if result["done"]:
            sess.spec = result.get("spec")
        db.commit()
        db.close()

        return {
            "session_id":  session_id,
            "transcribed": text,
            "done":        result["done"],
            "reply":       result.get("reply"),
            "spec":        result.get("spec"),
        }

    except ARIAException:
        raise
    except HTTPException:
        raise
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

# ── ROUTE 5 — generate app from completed interview ─────────

@router.post("/generate/{session_id}")
async def generate(session_id: str):
    try:
        session = _get_session_or_404(session_id)

        if not session.spec:
            raise SessionIncompleteError(session_id)

        spec     = dict(session.spec)
        language = session.language

        print(f"[interview/generate] Generating: {spec.get('app_name')}")

        result = await generate_app_code(spec)

        db2 = SessionLocal()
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
        db2.close()

        print(f"[interview/generate] Done. App ID: {app_id}")

        return {
            "app_id": app_id,
            "files":  result["files"],
            "spec":   spec,
        }

    except ARIAException:
        raise
    except Exception as e:
        import traceback; traceback.print_exc()
        raise GenerationError(str(e))