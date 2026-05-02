"""
services/whisper_service.py
----------------------------
Hybrid transcription service for ARIA.

Strategy (simple and correct):
  1. Try Deepgram Nova-2 first — excellent for English and accented speech
  2. If Deepgram returns empty/fails → Whisper API (best for other languages)
  3. If Whisper API fails → local Whisper model

No pre-detection step — that was causing the language lock-in bug.
Deepgram handles English natively. Whisper handles everything else.
"""

import os
import time
import tempfile
import httpx
import whisper

from core.config   import settings
from core.errors   import TranscriptionError
from utils.helpers import truncate_text, normalize_language_code

# ── CONSTANTS ────────────────────────────────────────────────

MIN_AUDIO_BYTES = 1_000
MAX_AUDIO_BYTES = settings.max_audio_size_bytes
MIN_TEXT_LENGTH = 3

NOISE_PHRASES = {
    "you", "thanks for watching", "thank you",
    "thank you for watching", ".", "..", "...",
    "bye", "goodbye", "[music]", "[applause]",
    "(music)", "(applause)", "uh", "um", "hmm",
}


# ── CLIENT SETUP ─────────────────────────────────────────────

def _setup_clients() -> tuple:
    """
    Initializes all transcription clients at startup.
    Returns: (local_model, openai_client, deepgram_available)
    """
    openai_client      = None
    deepgram_available = False
    local_model        = None

    # OpenAI Whisper API
    key = settings.openai_api_key
    if key and key.startswith("sk-") and len(key) > 20:
        try:
            from openai import OpenAI
            openai_client = OpenAI(api_key=key)
            print(f"[transcription] Whisper API: ✓ ready")
        except Exception as e:
            print(f"[transcription] Whisper API: ✗ {e}")

    # Deepgram
    dg_key = settings.deepgram_api_key
    if dg_key and len(dg_key) > 10:
        deepgram_available = True
        print(f"[transcription] Deepgram Nova-2: ✓ ready")
    else:
        print(f"[transcription] Deepgram Nova-2: ✗ no key configured")

    # Local Whisper — always load as emergency fallback
    try:
        print(f"[transcription] Loading local Whisper model...")
        start       = time.time()
        local_model = whisper.load_model("small")
        print(f"[transcription] Local Whisper: ✓ ready in {time.time()-start:.1f}s")
    except Exception as e:
        print(f"[transcription] Local Whisper: ✗ {e}")

    return local_model, openai_client, deepgram_available


_local_model, _openai_client, _deepgram_available = _setup_clients()


# ── VALIDATION ───────────────────────────────────────────────

def _validate_audio(audio_bytes: bytes) -> None:
    """Validates raw audio bytes before transcription."""
    size = len(audio_bytes)

    if size == 0:
        raise TranscriptionError(
            "No audio received. Please try recording again.")

    if size < MIN_AUDIO_BYTES:
        raise TranscriptionError(
            "Recording too short. Please speak for at least 1 second.")

    if size > MAX_AUDIO_BYTES:
        mb     = size / 1024 / 1024
        max_mb = MAX_AUDIO_BYTES / 1024 / 1024
        raise TranscriptionError(
            f"Recording too large ({mb:.1f}MB). Maximum is {max_mb:.0f}MB.")


def _validate_text(text: str) -> str:
    """Validates and cleans transcription result."""
    cleaned = text.strip().strip(".")

    if not cleaned:
        raise TranscriptionError(
            "No speech detected. Please speak clearly and try again.")

    if len(cleaned) < MIN_TEXT_LENGTH:
        raise TranscriptionError(
            "Could not understand the recording. Please try again.")

    if len(cleaned) < 6 and cleaned.lower() in NOISE_PHRASES:
        raise TranscriptionError(
            "Only background noise detected. "
            "Please speak clearly into your microphone.")

    return cleaned


# ── DEEPGRAM ─────────────────────────────────────────────────

async def _transcribe_deepgram(audio_bytes: bytes) -> dict | None:
    """
    Transcribes audio using Deepgram Nova-2.

    Deepgram auto-detects language — we do NOT pass a language hint.
    This avoids the lock-in problem. Nova-2 is excellent at:
    - English with any accent
    - Detecting when speech is not English

    Returns:
        dict with text and language, or None if failed/empty
    """
    url = "https://api.deepgram.com/v1/listen"

    params = {
        "model":        "nova-2",
        "detect_language": "true",   # auto-detect — no hint
        "smart_format": "true",
        "punctuate":    "true",
    }

    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type":  "audio/webm",
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                params  = params,
                headers = headers,
                content = audio_bytes,
            )

        if response.status_code != 200:
            print(f"[transcription/deepgram] HTTP {response.status_code}")
            return None

        data = response.json()

        transcript = (
            data["results"]
               ["channels"][0]
               ["alternatives"][0]
               ["transcript"]
        )
        confidence = (
            data["results"]
               ["channels"][0]
               ["alternatives"][0]
               .get("confidence", 0)
        )

        # get detected language from Deepgram
        detected_lang = (
            data["results"]
               ["channels"][0]
               .get("detected_language", "en")
        )

        print(
            f"[transcription/deepgram] "
            f"lang={detected_lang} "
            f"confidence={confidence:.2f} "
            f"text={truncate_text(transcript, 80)}"
        )

        if not transcript.strip():
            print(f"[transcription/deepgram] Empty result")
            return None

        return {
            "text":     transcript,
            "language": normalize_language_code(detected_lang),
        }

    except Exception as e:
        print(f"[transcription/deepgram] Failed: {e}")
        return None


# ── WHISPER API ───────────────────────────────────────────────

async def _transcribe_whisper_api(tmp_path: str) -> dict | None:
    """
    Transcribes audio using OpenAI Whisper API.
    No language hint — let Whisper detect naturally.

    Returns:
        dict with text and language, or None if failed
    """
    if not _openai_client:
        return None

    try:
        with open(tmp_path, "rb") as f:
            response = _openai_client.audio.transcriptions.create(
                model           = "whisper-1",
                file            = f,
                response_format = "verbose_json",
                # no language hint — auto-detect
            )

        text     = getattr(response, "text",     "") or ""
        language = getattr(response, "language", "en") or "en"

        print(
            f"[transcription/whisper] "
            f"lang={language} "
            f"text={truncate_text(text, 80)}"
        )

        if not text.strip():
            return None

        return {
            "text":     text,
            "language": normalize_language_code(language),
        }

    except Exception as e:
        print(f"[transcription/whisper] Failed: {e}")
        return None


# ── LOCAL WHISPER ─────────────────────────────────────────────

async def _transcribe_local(tmp_path: str) -> dict | None:
    """
    Emergency fallback — local Whisper small model.
    Used when both Deepgram and Whisper API are unavailable.
    """
    if not _local_model:
        return None

    try:
        result   = _local_model.transcribe(
            tmp_path, verbose=False, fp16=False, task="transcribe"
        )
        text     = result.get("text",     "") or ""
        language = result.get("language", "en") or "en"

        return {
            "text":     text,
            "language": normalize_language_code(language),
        }
    except Exception as e:
        print(f"[transcription/local] Failed: {e}")
        return None


# ── MAIN PUBLIC FUNCTION ─────────────────────────────────────

async def transcribe_audio(audio_bytes: bytes) -> dict:
    """
    Hybrid transcription — tries best engine first, falls back.

    Order:
    1. Deepgram Nova-2 (best for English + accents, auto-detects language)
    2. Whisper API (best for non-English, auto-detects language)
    3. Local Whisper (offline fallback)

    No pre-detection step — engines detect language themselves.
    """
    start = time.time()
    _validate_audio(audio_bytes)
    print(f"[transcription] Received {len(audio_bytes):,} bytes")

    tmp_path = None
    result   = None
    mode     = "unknown"

    try:
        # write temp file for Whisper
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".webm",
            prefix="aria_audio_"
        ) as tmp:
            tmp.write(audio_bytes)
            tmp_path = tmp.name

        # ── 1. Try Deepgram ───────────────────────────────────
        if _deepgram_available:
            print(f"[transcription] Trying Deepgram Nova-2...")
            result = await _transcribe_deepgram(audio_bytes)
            if result:
                mode = "deepgram"

        # ── 2. Try Whisper API ────────────────────────────────
        if not result and _openai_client:
            print(f"[transcription] Trying Whisper API...")
            result = await _transcribe_whisper_api(tmp_path)
            if result:
                mode = "whisper-api"

        # ── 3. Local fallback ─────────────────────────────────
        if not result:
            print(f"[transcription] Trying local Whisper...")
            result = await _transcribe_local(tmp_path)
            if result:
                mode = "local"

        # ── All failed ────────────────────────────────────────
        if not result:
            raise TranscriptionError(
                "Transcription failed. Please try again or use text input."
            )

    except TranscriptionError:
        raise

    except Exception as e:
        print(f"[transcription] Unexpected error: {e}")
        raise TranscriptionError(
            f"Transcription failed: {type(e).__name__}"
        )

    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    # validate
    text     = _validate_text(result["text"])
    language = result["language"]

    duration_ms = int((time.time() - start) * 1000)
    confidence  = (
        "high"   if len(text) > 20 else
        "medium" if len(text) > 8  else
        "low"
    )

    print(
        f"[transcription] ✓ {duration_ms}ms | "
        f"engine={mode} | "
        f"lang={language} | "
        f"text='{truncate_text(text, 80)}'"
    )

    return {
        "text":        text,
        "language":    language,
        "confidence":  confidence,
        "duration_ms": duration_ms,
        "mode":        mode,
    }


# ── INFO ─────────────────────────────────────────────────────

def get_model_info() -> dict:
    """Returns current transcription backend info."""
    engines = []
    if _deepgram_available:
        engines.append("deepgram-nova-2")
    if _openai_client:
        engines.append("whisper-api")
    if _local_model:
        engines.append("whisper-local")

    return {
        "mode":    "hybrid" if len(engines) > 1 else "single",
        "engines": engines,
        "status":  "ready",
        "routing": "deepgram-first → whisper-api → local",
    }