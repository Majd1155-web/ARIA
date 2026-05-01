"""
services/whisper_service.py
----------------------------
Voice transcription service for ARIA.

Supports two modes, selected automatically at startup:

  API mode (preferred):
    Uses OpenAI's hosted Whisper API — their largest model
    running on GPU. Best accuracy on any accent, any language.
    Requires OPENAI_API_KEY in .env.
    Cost: ~$0.006 per minute of audio (negligible).

  Local mode (fallback):
    Uses the Whisper "small" model running on your CPU.
    Free, works offline, slightly lower accuracy.
    Used automatically when no OpenAI key is configured.

The rest of the app always calls transcribe_audio() —
it never needs to know which mode is active.
"""

import os
import time
import tempfile
import whisper

from core.config   import settings
from core.errors   import TranscriptionError
from utils.helpers import truncate_text

# ── CONSTANTS ────────────────────────────────────────────────

MIN_AUDIO_BYTES = 1_000
MAX_AUDIO_BYTES = settings.max_audio_size_bytes

NOISE_PHRASES = {
    "you", "thanks for watching", "thank you",
    "thank you for watching", ".", "..", "...",
    "bye", "goodbye", "[music]", "[applause]",
    "(music)", "(applause)", "uh", "um", "hmm",
}

MIN_TEXT_LENGTH = 3


# ── MODE DETECTION ───────────────────────────────────────────

def _detect_mode() -> str:
    """
    Determines which transcription mode to use based on config.

    Returns "api" if OpenAI API key is configured and looks valid.
    Returns "local" otherwise.

    Called once at module load — mode is fixed for the lifetime
    of the server process.
    """
    key = settings.openai_api_key
    if key and key.startswith("sk-") and len(key) > 20:
        return "api"
    return "local"


_MODE = _detect_mode()


# ── MODEL / CLIENT LOADING ───────────────────────────────────

def _setup() -> tuple:
    """
    Sets up the transcription backend based on detected mode.

    API mode:   initializes OpenAI client
    Local mode: loads Whisper model into memory

    Returns:
        tuple of (local_model | None, openai_client | None)
    """
    if _MODE == "api":
        try:
            from openai import OpenAI
            client = OpenAI(api_key=settings.openai_api_key)
            print(f"[whisper] Mode: API (OpenAI Whisper)")
            return None, client
        except ImportError:
            print("[whisper] OpenAI package not found — falling back to local")
        except Exception as e:
            print(f"[whisper] API setup failed ({e}) — falling back to local")

    # local mode
    print(f"[whisper] Mode: LOCAL (small model)")
    start = time.time()
    model = whisper.load_model("small")
    print(f"[whisper] Local model ready in {time.time()-start:.1f}s")
    return model, None


_local_model, _api_client = _setup()


# ── VALIDATION ───────────────────────────────────────────────

def _validate_audio(audio_bytes: bytes) -> None:
    """
    Validates raw audio bytes before transcription.

    Raises TranscriptionError if:
    - Audio is empty
    - Audio is below minimum size (likely silence or a tap)
    - Audio exceeds maximum size limit
    """
    size = len(audio_bytes)

    if size == 0:
        raise TranscriptionError("No audio received. Please try recording again.")

    if size < MIN_AUDIO_BYTES:
        raise TranscriptionError(
            "Recording too short. Please speak for at least 1 second."
        )

    if size > MAX_AUDIO_BYTES:
        mb     = size / 1024 / 1024
        max_mb = MAX_AUDIO_BYTES / 1024 / 1024
        raise TranscriptionError(
            f"Recording too large ({mb:.1f}MB). "
            f"Maximum is {max_mb:.0f}MB."
        )


def _validate_text(text: str) -> str:
    """
    Validates the transcription result from Whisper.

    Cleans and checks for empty text, noise phrases,
    and minimum meaningful length.

    Returns cleaned text or raises TranscriptionError.
    """
    cleaned = text.strip()

    if not cleaned:
        raise TranscriptionError(
            "No speech detected. Please speak clearly and try again."
        )

    if len(cleaned) < MIN_TEXT_LENGTH:
        raise TranscriptionError(
            "Could not understand the recording. Please try again."
        )

    if cleaned.lower().rstrip(".") in NOISE_PHRASES:
        raise TranscriptionError(
            "Only background noise detected. "
            "Please speak clearly into your microphone."
        )

    return cleaned


# ── TRANSCRIPTION BACKENDS ───────────────────────────────────

def _is_likely_english(text: str) -> bool:
    """
    Checks if text is likely English based on character composition.
    Returns True if more than 70% of alphabetic characters are ASCII.
    """
    if not text:
        return False
    alpha_chars = [c for c in text if c.isalpha()]
    if not alpha_chars:
        return False
    ascii_chars = [c for c in alpha_chars if ord(c) < 128]
    return (len(ascii_chars) / len(alpha_chars)) > 0.70

async def _transcribe_api(audio_bytes: bytes, tmp_path: str) -> dict:
    """
    Transcribes audio using OpenAI's Whisper API.

    Key settings:
    - response_format="verbose_json" gives us language detection
    - No language hint = auto-detect (correct for multilingual support)
    - The API transcribes, never translates

    If Whisper incorrectly detects language, the user can
    simply type their message using the text input instead.
    This is the standard approach used by all major voice apps.
    """
    with open(tmp_path, "rb") as f:
        response = _api_client.audio.transcriptions.create(
            model           = "whisper-1",
            file            = f,
            response_format = "verbose_json",
        )

    text     = getattr(response, "text",     "") or ""
    language = getattr(response, "language", "en") or "en"

    print(f"[whisper/api] lang={language} text={truncate_text(text, 80)}")

    return {"text": text, "language": language}
async def _transcribe_local(tmp_path: str) -> dict:
    """
    Transcribes audio using the local Whisper model.

    Runs on CPU — slower than API but free and offline.
    fp16=False prevents the FP16-not-supported warning on CPU.

    Args:
        tmp_path: path to the saved temp audio file

    Returns:
        dict with text and language
    """
    result = _local_model.transcribe(
        tmp_path,
        verbose = False,
        fp16    = False,
        task    = "transcribe",
    )

    text     = result.get("text",     "") or ""
    language = result.get("language", "en") or "en"

    return {"text": text, "language": language}


# ── MAIN PUBLIC FUNCTION ─────────────────────────────────────

async def transcribe_audio(audio_bytes: bytes) -> dict:
    """
    Transcribes audio bytes to text.

    Automatically uses API mode if OpenAI key is configured,
    otherwise falls back to local Whisper.

    Args:
        audio_bytes: raw audio from browser MediaRecorder (webm)

    Returns:
        dict with:
            text        — cleaned transcribed string
            language    — ISO language code ("en", "ar", "fr" etc)
            confidence  — "high" | "medium" | "low"
            duration_ms — processing time in milliseconds
            mode        — "api" or "local"

    Raises:
        TranscriptionError: if audio is invalid or transcription fails
    """
    start = time.time()

    # validate input
    _validate_audio(audio_bytes)
    print(f"[whisper] Received {len(audio_bytes):,} bytes | mode={_MODE}")

    # write to temp file
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".webm",
            prefix="aria_audio_"
        ) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        # transcribe with appropriate backend
        if _MODE == "api" and _api_client:
            result = await _transcribe_api(audio_bytes, tmp_path)
        else:
            result = await _transcribe_local(tmp_path)

    except TranscriptionError:
        raise

    except Exception as e:
        print(f"[whisper] Transcription error: {e}")
        # if API fails, try local as emergency fallback
        if _MODE == "api" and _local_model:
            print("[whisper] API failed — attempting local fallback")
            try:
                result = await _transcribe_local(tmp_path)
            except Exception as fallback_err:
                raise TranscriptionError(
                    f"Transcription failed: {type(e).__name__}"
                )
        else:
            raise TranscriptionError(
                f"Transcription failed: {type(e).__name__}"
            )

    finally:
        # always delete temp file
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    # validate result
    text     = _validate_text(result["text"])

    # normalize language code — Whisper sometimes returns full names
    from utils.helpers import normalize_language_code
    language = normalize_language_code(result.get("language", "en"))

    # calculate confidence
    duration_ms = int((time.time() - start) * 1000)
    if len(text) > 20 and language != "unknown":
        confidence = "high"
    elif len(text) > 8:
        confidence = "medium"
    else:
        confidence = "low"

    print(
        f"[whisper] ✓ {duration_ms}ms | "
        f"lang={language} | "
        f"confidence={confidence} | "
        f"text='{truncate_text(text, 80)}'"
    )

    return {
        "text":        text,
        "language":    language,
        "confidence":  confidence,
        "duration_ms": duration_ms,
        "mode":        _MODE,
    }


# ── INFO ─────────────────────────────────────────────────────

def get_model_info() -> dict:
    """
    Returns current transcription backend info.
    Used by the /health endpoint.
    """
    return {
        "mode":   _MODE,
        "model":  "whisper-1" if _MODE == "api" else "small",
        "status": "ready",
        "device": "api" if _MODE == "api" else "cpu",
    }