"""
routers/transcribe.py
---------------------
Standalone transcription endpoint for ARIA.

Provides a dedicated /transcribe route that converts voice audio
to text without starting an interview session. Used by the frontend
to show users what was heard before sending to Claude, giving them
a chance to review and edit their description.

This separation means transcription can be used independently
in any future feature — refinement loop, hosting guide, etc.
"""

from fastapi  import APIRouter, UploadFile, File

from core.errors              import ARIAException
from core.security            import sanitize_text_input
from services.whisper_service import transcribe_audio, get_model_info

router = APIRouter(prefix="/transcribe", tags=["Transcription"])


@router.post("")
async def transcribe_voice(audio: UploadFile = File(...)):
    """
    Transcribes a voice recording to text.

    Standalone endpoint — does not start an interview or
    interact with Claude. Simply converts audio to text
    and returns the result with language detection.

    The frontend uses this to show users what ARIA heard
    before committing to the interview pipeline.

    Args:
        audio: uploaded audio file (webm from browser MediaRecorder)

    Returns:
        dict with:
            text        — transcribed and sanitized string
            language    — detected ISO language code
            confidence  — "high" | "medium" | "low"
            duration_ms — transcription time in milliseconds
            mode        — "api" or "local"

    Raises:
        TranscriptionError (422): audio invalid or no speech detected
        ARIAException (500):      unexpected transcription failure
    """
    try:
        contents      = await audio.read()
        transcription = await transcribe_audio(contents)

        # sanitize before returning to frontend
        text = sanitize_text_input(transcription["text"])

        return {
            "text":        text,
            "language":    transcription.get("language",    "en"),
            "confidence":  transcription.get("confidence",  "medium"),
            "duration_ms": transcription.get("duration_ms", 0),
            "mode":        transcription.get("mode",        "local"),
        }

    except ARIAException:
        raise

    except Exception as e:
        import traceback
        traceback.print_exc()
        from core.errors import TranscriptionError
        raise TranscriptionError(f"Transcription failed: {type(e).__name__}")


@router.get("/info")
async def transcription_info():
    """
    Returns information about the active transcription backend.

    Useful for the frontend to show users which mode is active
    and for debugging transcription quality issues.

    Returns:
        dict with model name, mode, and status
    """
    return get_model_info()