"""
schemas/app.py
--------------
Pydantic schemas for app management endpoints.
Used for retrieving, updating, and managing generated apps.
"""

from pydantic import BaseModel
from typing import Optional, Any
from datetime import datetime


class AppSummary(BaseModel):
    """
    Lightweight app summary for listing user's apps.
    Doesn't include full file contents to keep responses small.
    """
    id:          str
    app_name:    str
    description: Optional[str]
    language:    str
    version:     int
    created_at:  datetime


class AppDetail(AppSummary):
    """
    Full app detail including generated files.
    Returned when user opens a specific app.
    """
    spec:  Optional[Any]
    files: Optional[list]


class RefinementRequest(BaseModel):
    """
    Request to update an existing generated app.
    User describes what they want changed.
    """
    app_id: str = ""
    text:   str = ""