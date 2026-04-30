"""
schemas/interview.py
--------------------
Pydantic schemas for the interview API endpoints.
These define exactly what data comes IN to each endpoint
and what data goes OUT. FastAPI uses these for automatic
validation and API documentation.
"""

from pydantic import BaseModel, Field
from typing import Optional, Any


class TextInputRequest(BaseModel):
    """
    Request body for text-based interview input.
    Used when the user types instead of speaking.
    """
    text: str = Field(
        ...,
        min_length=3,
        max_length=5000,
        description="User's app description or answer to ARIA's question"
    )


class InterviewResponse(BaseModel):
    """
    Response returned after each interview turn.
    Frontend uses 'done' to decide whether to show
    the next question or trigger code generation.
    """
    session_id:  str            # UUID of the interview session
    transcribed: str            # what the user said (voice→text or typed)
    language:    str            # detected language code (en, ar, fr etc)
    done:        bool           # True = interview complete, generate now
    reply:       Optional[str]  # ARIA's next question (null if done=True)
    spec:        Optional[Any]  # structured app spec (null if done=False)


class GenerateResponse(BaseModel):
    """
    Response returned after successful code generation.
    Contains all generated files and the final spec.
    """
    app_id: str       # UUID of the created ARIAApp record
    files:  list      # list of {path: str, content: str}
    spec:   dict      # the full app specification