"""
services/whisper_service.py
----------------------------
Voice transcription service for ARIA.
Converts audio recordings to text using OpenAI's Whisper model.
Runs locally — no API calls, no cost, works offline.
"""

import os
import whisper
import tempfile

from core.config import settings
from utils.helpers import truncate_text

# ── Load Whisper model once at startup ──────────────────────
# "small" balances speed and accuracy well for most accents.
# Upgrade to "medium" for better accuracy at the cost of speed.
print("Loading Whisper model...")
_model = whisper.load_model("small")
print("Whisper ready.")


async def transcribe_audio(audio_bytes: bytes) -> dict:
    """
    Transcribes audio bytes to text using local Whisper model.

    Saves the audio to a temporary file (required by Whisper),
    runs transcription, then deletes the temp file immediately.
    Nothing is stored permanently — the audio is gone after
    this function returns.

    Args:
        audio_bytes: raw audio data from browser MediaRecorder
                     (webm format)

    Returns:
        dict with:
            text     — transcribed string
            language — detected ISO language code (e.g. "en", "ar")
    """
    # write to temp file — Whisper requires a file path, not bytes
    with tempfile.NamedTemporaryFile(delete=False, suffix=".webm") as tmp:
        tmp.write(audio_bytes)
        tmp_path = tmp.name

    try:
        result = _model.transcribe(tmp_path)
    finally:
        # always delete the temp file even if transcription fails
        os.unlink(tmp_path)

    text = result["text"].strip()
    lang = result.get("language", "en")

    print(f"[whisper] Transcribed ({lang}): {truncate_text(text, 100)}")

    return {
        "text":     text,
        "language": lang,
    }