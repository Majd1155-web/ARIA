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
        "hi": "Hindi",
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


# ── LANGUAGE UTILITIES ───────────────────────────────────────

# supported languages with their properties
# "Indian" maps to Hindi (hi) — the most widely spoken Indian language
LANGUAGE_MAP = {
    "en": {"name": "English",    "native": "English",    "rtl": False, "flag": "🇬🇧"},
    "ar": {"name": "Arabic",     "native": "العربية",    "rtl": True,  "flag": "🇸🇦"},
    "fr": {"name": "French",     "native": "Français",   "rtl": False, "flag": "🇫🇷"},
    "es": {"name": "Spanish",    "native": "Español",    "rtl": False, "flag": "🇪🇸"},
    "de": {"name": "German",     "native": "Deutsch",    "rtl": False, "flag": "🇩🇪"},
    "it": {"name": "Italian",    "native": "Italiano",   "rtl": False, "flag": "🇮🇹"},
    "pt": {"name": "Portuguese", "native": "Português",  "rtl": False, "flag": "🇵🇹"},
    "tr": {"name": "Turkish",    "native": "Türkçe",     "rtl": False, "flag": "🇹🇷"},
    "ru": {"name": "Russian",    "native": "Русский",    "rtl": False, "flag": "🇷🇺"},
    "zh": {"name": "Chinese",    "native": "中文",        "rtl": False, "flag": "🇨🇳"},
    "ja": {"name": "Japanese",   "native": "日本語",      "rtl": False, "flag": "🇯🇵"},
    "ko": {"name": "Korean",     "native": "한국어",      "rtl": False, "flag": "🇰🇷"},
    "nl": {"name": "Dutch",      "native": "Nederlands",  "rtl": False, "flag": "🇳🇱"},
    "pl": {"name": "Polish",     "native": "Polski",      "rtl": False, "flag": "🇵🇱"},
    "sv": {"name": "Swedish",    "native": "Svenska",     "rtl": False, "flag": "🇸🇪"},
    "he": {"name": "Hebrew",     "native": "עברית",       "rtl": True,  "flag": "🇮🇱"},
    "fa": {"name": "Persian",    "native": "فارسی",       "rtl": True,  "flag": "🇮🇷"},
    "ur": {"name": "Urdu",       "native": "اردو",        "rtl": True,  "flag": "🇵🇰"},
    # Indian languages
    "hi": {"name": "Hindi",      "native": "हिन्दी",      "rtl": False, "flag": "🇮🇳"},
    "bn": {"name": "Bengali",    "native": "বাংলা",       "rtl": False, "flag": "🇮🇳"},
    "ta": {"name": "Tamil",      "native": "தமிழ்",       "rtl": False, "flag": "🇮🇳"},
    "te": {"name": "Telugu",     "native": "తెలుగు",      "rtl": False, "flag": "🇮🇳"},
    "mr": {"name": "Marathi",    "native": "मराठी",       "rtl": False, "flag": "🇮🇳"},
    "gu": {"name": "Gujarati",   "native": "ગુજરાતી",     "rtl": False, "flag": "🇮🇳"},
    "kn": {"name": "Kannada",    "native": "ಕನ್ನಡ",       "rtl": False, "flag": "🇮🇳"},
    "ml": {"name": "Malayalam",  "native": "മലയാളം",      "rtl": False, "flag": "🇮🇳"},
    "pa": {"name": "Punjabi",    "native": "ਪੰਜਾਬੀ",      "rtl": False, "flag": "🇮🇳"},
}


def get_language_info(code: str) -> dict:
    """
    Returns full language information for a given ISO code.

    Args:
        code: ISO 639-1 language code (e.g. "en", "ar", "fr")

    Returns:
        dict with name, native name, RTL flag, and emoji flag.
        Falls back to English info if code is unknown.
    """
    normalized = code.lower().strip() if code else "en"
    return LANGUAGE_MAP.get(normalized, {
        "name":   normalized.upper(),
        "native": normalized.upper(),
        "rtl":    False,
        "flag":   "🌐",
    })


def is_rtl_language(code: str) -> bool:
    """
    Returns True if the language is written right-to-left.
    Used to set dir="rtl" on generated app interfaces.

    Args:
        code: ISO 639-1 language code

    Returns:
        True for Arabic, Hebrew, Persian, Urdu. False otherwise.
    """
    info = get_language_info(code)
    return info.get("rtl", False)


def get_language_name(code: str) -> str:
    """
    Returns the English name of a language from its ISO code.

    Args:
        code: ISO 639-1 language code

    Returns:
        English language name (e.g. "Arabic", "French")
    """
    return get_language_info(code)["name"]


def normalize_language_code(code: str) -> str:
    """
    Normalizes a language code to a known supported code.
    Falls back to "en" for unknown or invalid codes.

    Whisper sometimes returns unexpected codes like "korean"
    instead of "ko" or "indian" instead of "hi" —
    this handles all known variations.

    Args:
        code: raw language code from Whisper

    Returns:
        normalized ISO 639-1 code
    """
    if not code:
        return "en"

    normalized = code.lower().strip()

    # handle full language names Whisper sometimes returns
    name_to_code = {v["name"].lower(): k for k, v in LANGUAGE_MAP.items()}
    if normalized in name_to_code:
        return name_to_code[normalized]

    # handle known variations and colloquial names
    variations = {
        # Asian
        "korean":     "ko",
        "chinese":    "zh",
        "japanese":   "ja",
        # Middle Eastern
        "arabic":     "ar",
        "persian":    "fa",
        "hebrew":     "he",
        "urdu":       "ur",
        # European
        "english":    "en",
        "french":     "fr",
        "spanish":    "es",
        "german":     "de",
        "portuguese": "pt",
        "russian":    "ru",
        "turkish":    "tr",
        "dutch":      "nl",
        "polish":     "pl",
        "swedish":    "sv",
        "italian":    "it",
        # Indian — "indian" maps to Hindi as most common
        "indian":     "hi",
        "hindi":      "hi",
        "bengali":    "bn",
        "tamil":      "ta",
        "telugu":     "te",
        "marathi":    "mr",
        "gujarati":   "gu",
        "kannada":    "kn",
        "malayalam":  "ml",
        "punjabi":    "pa",
    }
    if normalized in variations:
        return variations[normalized]

    # if it looks like a valid 2-letter code use it
    if len(normalized) == 2 and normalized.isalpha():
        return normalized

    return "en"