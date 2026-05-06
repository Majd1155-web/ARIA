"""
services/whisper_service.py
----------------------------
Hybrid transcription service for ARIA.

Strategy — language is always known (user selects it in the UI):
  - Deepgram Nova-2: used for all languages it supports (fast, accurate)
  - Whisper API:     used for all languages Deepgram does NOT support
  - Local Whisper:   emergency fallback when both APIs fail

No auto-detection — language is passed explicitly on every call.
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

# Languages supported by Deepgram Nova-2.
# Everything outside this set is routed to Whisper.
DEEPGRAM_SUPPORTED_LANGUAGES = {
    "en", "es", "fr", "de", "pt", "hi", "ja", "ko", "zh",
    "ru", "tr", "it", "nl", "sv", "no", "da", "id", "pl",
    "uk", "ro", "bg", "cs", "sk", "hu", "fi", "ca", "ta",
    "te", "ms", "th", "vi",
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
        raise TranscriptionError("No audio received. Please try recording again.")

    if size < MIN_AUDIO_BYTES:
        raise TranscriptionError("Recording too short. Please speak for at least 1 second.")

    if size > MAX_AUDIO_BYTES:
        mb     = size / 1024 / 1024
        max_mb = MAX_AUDIO_BYTES / 1024 / 1024
        raise TranscriptionError(
            f"Recording too large ({mb:.1f}MB). Maximum is {max_mb:.0f}MB.")


def _validate_text(text: str) -> str:
    """Validates and cleans transcription result."""
    cleaned = text.strip().strip(".")

    if not cleaned:
        raise TranscriptionError("No speech detected. Please speak clearly and try again.")

    if len(cleaned) < MIN_TEXT_LENGTH:
        raise TranscriptionError("Could not understand the recording. Please try again.")

    if len(cleaned) < 6 and cleaned.lower() in NOISE_PHRASES:
        raise TranscriptionError(
            "Only background noise detected. Please speak clearly into your microphone.")

    return cleaned


# ── DEEPGRAM ─────────────────────────────────────────────────

async def _transcribe_deepgram(audio_bytes: bytes, language: str) -> dict | None:
    """
    Transcribes audio using Deepgram Nova-2 with an explicit language hint.
    No auto-detection — language is always known.

    Args:
        audio_bytes: raw webm/opus audio
        language:    ISO 639-1 code e.g. "en", "fr", "hi"

    Returns:
        dict with text and language, or None if failed/empty
    """
    url = "https://api.deepgram.com/v1/listen"

    params = {
        "model":        "nova-2",
        "language":     language,       # explicit — no detect_language
        "smart_format": "true",
        "punctuate":    "true",
        # "encoding":     "opus",
        # "sample_rate":  "48000",
    }

    headers = {
        "Authorization": f"Token {settings.deepgram_api_key}",
        "Content-Type":  "audio/webm;codecs=opus",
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
            print(f"[transcription/deepgram] HTTP {response.status_code}: {response.text[:200]}")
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

        print(
            f"[transcription/deepgram] "
            f"lang={language} "
            f"confidence={confidence:.2f} "
            f"text={truncate_text(transcript, 80)}"
        )

        if not transcript.strip():
            print(f"[transcription/deepgram] Empty result")
            return None

        return {
            "text":       transcript,
            "language":   language,
            "confidence": confidence,
        }

    except Exception as e:
        print(f"[transcription/deepgram] Failed: {e}")
        return None


# ── WHISPER API ───────────────────────────────────────────────

async def _transcribe_whisper_api(tmp_path: str, language: str) -> dict | None:
    """
    Transcribes audio using OpenAI Whisper API with an explicit language hint.

    Args:
        tmp_path: path to temp audio file
        language: ISO 639-1 code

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
                language        = language,   # explicit hint — no auto-detection
                response_format = "verbose_json",
            )

        text = getattr(response, "text", "") or ""

        print(
            f"[transcription/whisper] "
            f"lang={language} "
            f"text={truncate_text(text, 80)}"
        )

        if not text.strip():
            return None

        return {
            "text":     text,
            "language": language,
        }

    except Exception as e:
        print(f"[transcription/whisper] Failed: {e}")
        return None


# ── LOCAL WHISPER ─────────────────────────────────────────────

async def _transcribe_local(tmp_path: str, language: str) -> dict | None:
    """
    Emergency fallback — local Whisper small model with explicit language.
    """
    if not _local_model:
        return None

    try:
        result = _local_model.transcribe(
            tmp_path,
            language = language,
            verbose  = False,
            fp16     = False,
            task     = "transcribe",
        )
        text = result.get("text", "") or ""

        return {
            "text":     text,
            "language": language,
        }
    except Exception as e:
        print(f"[transcription/local] Failed: {e}")
        return None


# ── MAIN PUBLIC FUNCTION ─────────────────────────────────────

async def transcribe_audio(audio_bytes: bytes, language: str = "en") -> dict:
    """
    Transcribes audio using the best engine for the given language.

    Routing:
      - Language in DEEPGRAM_SUPPORTED_LANGUAGES → Deepgram Nova-2
      - Language NOT in that set               → Whisper API directly
      - If the chosen engine fails             → Local Whisper fallback

    Language is always explicit — no auto-detection anywhere.

    Args:
        audio_bytes: raw audio from the browser (webm/opus)
        language:    ISO 639-1 code selected by the user in the UI

    Returns:
        dict with text, language, confidence, duration_ms, mode
    """
    start = time.time()
    _validate_audio(audio_bytes)

    lang = normalize_language_code(language) or "en"
    use_deepgram = lang in DEEPGRAM_SUPPORTED_LANGUAGES and _deepgram_available

    print(f"[transcription] Received {len(audio_bytes):,} bytes | lang={lang} | engine={'deepgram' if use_deepgram else 'whisper'}")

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

        # ── Route to correct engine ───────────────────────────
        if use_deepgram:
            print(f"[transcription] → Deepgram Nova-2 (lang={lang})")
            result = await _transcribe_deepgram(audio_bytes, lang)
            if result:
                mode = "deepgram"
            else:
                # Deepgram failed — fall through to Whisper
                print(f"[transcription] Deepgram failed — falling back to Whisper API")
                result = await _transcribe_whisper_api(tmp_path, lang)
                if result:
                    mode = "whisper-api"
        else:
            print(f"[transcription] → Whisper API (lang={lang}, not in Deepgram set)")
            result = await _transcribe_whisper_api(tmp_path, lang)
            if result:
                mode = "whisper-api"

        # ── Local fallback if both APIs failed ────────────────
        if not result:
            print(f"[transcription] Both APIs failed — trying local Whisper")
            result = await _transcribe_local(tmp_path, lang)
            if result:
                mode = "local"

        # ── All failed ────────────────────────────────────────
        if not result:
            raise TranscriptionError(
                "Transcription failed. Please try again or use text input.")

    except TranscriptionError:
        raise

    except Exception as e:
        print(f"[transcription] Unexpected error: {e}")
        raise TranscriptionError(f"Transcription failed: {type(e).__name__}")

    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except Exception:
                pass

    text     = _validate_text(result["text"])
    duration_ms = int((time.time() - start) * 1000)
    confidence  = (
        "high"   if len(text) > 20 else
        "medium" if len(text) > 8  else
        "low"
    )

    print(
        f"[transcription] ✓ {duration_ms}ms | "
        f"engine={mode} | lang={lang} | "
        f"text='{truncate_text(text, 80)}'"
    )

    return {
        "text":        text,
        "language":    lang,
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
        "routing": "deepgram (supported langs) → whisper (unsupported langs) → local (fallback)",
    }