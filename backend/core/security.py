"""
core/security.py
----------------
Security utilities for ARIA backend.
Handles input sanitization, rate limiting helpers,
and security validation functions.
These are used across routers and services to enforce
security rules consistently.
"""

import re
import html
from typing import Optional


def sanitize_text_input(text: str, max_length: int = 5000) -> str:
    """
    Sanitizes free-text input from users before passing to Claude.

    Steps:
    1. Strip leading/trailing whitespace
    2. Escape HTML special characters to prevent XSS
    3. Remove null bytes which can cause parsing issues
    4. Enforce maximum length to prevent token abuse

    Args:
        text: raw user input string
        max_length: maximum allowed characters (default 5000)

    Returns:
        cleaned, safe string
    """
    if not text:
        return ""

    # strip whitespace
    text = text.strip()

    # remove null bytes
    text = text.replace("\x00", "")

    # escape HTML special characters
    text = html.escape(text, quote=False)

    # enforce length limit
    if len(text) > max_length:
        text = text[:max_length]

    return text


def sanitize_filename(filename: str) -> str:
    """
    Sanitizes a filename to prevent path traversal attacks.
    Removes any characters that could be used to escape
    the intended directory (../, /, \\ etc).

    Args:
        filename: raw filename string

    Returns:
        safe filename with only alphanumeric, dash, underscore, dot
    """
    # remove path separators and dangerous characters
    filename = re.sub(r'[^\w\-_\.]', '_', filename)
    # prevent hidden files or relative paths
    filename = filename.lstrip('.')
    return filename or "file"


def is_safe_url(url: str) -> bool:
    """
    Validates that a URL is safe to redirect to or fetch from.
    Prevents SSRF (Server Side Request Forgery) attacks by
    blocking internal network addresses.

    Args:
        url: URL string to validate

    Returns:
        True if safe, False if potentially malicious
    """
    blocked_patterns = [
        r'localhost',
        r'127\.0\.0\.',
        r'0\.0\.0\.0',
        r'192\.168\.',
        r'10\.\d+\.\d+\.',
        r'169\.254\.',  # AWS metadata endpoint
        r'file://',
        r'ftp://',
    ]
    url_lower = url.lower()
    return not any(re.search(p, url_lower) for p in blocked_patterns)


def validate_session_id(session_id: str) -> bool:
    """
    Validates that a session ID matches the expected UUID format.
    Prevents injection attacks through malformed session IDs.

    Args:
        session_id: session ID string from request

    Returns:
        True if valid UUID format, False otherwise
    """
    uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    return bool(re.match(uuid_pattern, session_id.lower()))