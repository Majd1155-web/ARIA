"""
utils/helpers.py
----------------
Shared utility functions used across ARIA's routers and services.
Keep functions here small, pure, and well-tested.
"""

import json
import re
from typing import Optional


def extract_json_from_text(text: str) -> Optional[dict]:
    """
    Extracts a JSON object from a Claude response that may contain
    surrounding text, markdown fences, or other noise.

    Handles these common Claude output formats:
    - Raw JSON: {"key": "value"}
    - Markdown fenced: ```json\n{"key": "value"}\n```
    - Mixed text: "Here is the result:\n{"key": "value"}"

    Args:
        text: raw string from Claude API response

    Returns:
        parsed dict if JSON found and valid, None otherwise
    """
    if not text:
        return None

    # strip markdown code fences
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    elif "```" in text:
        text = text.split("```")[1].split("```")[0].strip()

    # find outermost JSON object boundaries
    start = text.find("{")
    end   = text.rfind("}") + 1

    if start == -1 or end <= start:
        return None

    raw = text[start:end]

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def detect_language_name(code: str) -> str:
    """
    Converts a Whisper language code to a human readable name.
    Used for displaying language in the UI.

    Args:
        code: ISO language code (e.g. "en", "ar", "fr")

    Returns:
        human readable language name
    """
    language_map = {
        "en": "English",
        "ar": "Arabic",
        "fr": "French",
        "es": "Spanish",
        "de": "German",
        "it": "Italian",
        "pt": "Portuguese",
        "zh": "Chinese",
        "ja": "Japanese",
        "ko": "Korean",
        "tr": "Turkish",
        "ru": "Russian",
    }
    return language_map.get(code.lower(), code.upper())


def truncate_text(text: str, max_chars: int = 200) -> str:
    """
    Truncates text to a maximum length for safe logging.
    Prevents sensitive user data from flooding logs.

    Args:
        text: text to truncate
        max_chars: maximum characters to keep

    Returns:
        truncated string with ellipsis if shortened
    """
    if len(text) <= max_chars:
        return text
    return text[:max_chars] + "..."


def count_tokens_estimate(text: str) -> int:
    """
    Rough estimate of token count for a text string.
    Uses the common approximation of 4 characters per token.
    Used for pre-flight checks before sending to Claude.

    Args:
        text: input string

    Returns:
        estimated token count
    """
    return len(text) // 4