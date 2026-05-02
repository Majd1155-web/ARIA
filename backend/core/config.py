"""
core/config.py
--------------
Central configuration for ARIA backend.
All environment variables are loaded here once and imported
everywhere else. Never use os.getenv() directly in other files.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache
import secrets


class Settings(BaseSettings):
    """
    Application settings loaded from .env file.
    pydantic_settings validates types at startup — if a required
    variable is missing it raises a clear error immediately.
    """

    # ── AI Services ─────────────────────────────────────────
    anthropic_api_key: str
    openai_api_key: str = ""
    deepgram_api_key:  str = ""

    # ── Database ────────────────────────────────────────────
    database_url: str
    db_type: str = "supabase"

    # ── Supabase ────────────────────────────────────────────
    supabase_url: str = ""
    supabase_key: str = ""

    # ── Application ─────────────────────────────────────────
    app_name: str = "ARIA"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = True

    # ── Frontend ────────────────────────────────────────────
    frontend_url: str = "http://localhost:3000"

    # ── Security ────────────────────────────────────────────
    # Used for signing JWT tokens in Phase 9 (Auth)
    secret_key: str = secrets.token_hex(32)
    access_token_expire_minutes: int = 60

    # ── Rate Limiting ───────────────────────────────────────
    rate_limit_per_minute: int = 60

    # ── Token Limits Per Plan ───────────────────────────────
    starter_max_tokens: int    = 50000
    pro_max_tokens: int        = 200000
    enterprise_max_tokens: int = 1000000

    # ── File Storage ────────────────────────────────────────
    max_audio_size_bytes: int = 10485760  # 10MB
    temp_dir: str = "./tmp"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"

    def is_production(self) -> bool:
        """Returns True if running in production mode."""
        return self.environment.lower() == "production"

    def is_development(self) -> bool:
        """Returns True if running in development mode."""
        return self.environment.lower() == "development"

    def get_plan_token_limit(self, plan: str) -> int:
        """
        Returns the Claude API token limit for a given plan.

        Args:
            plan: "starter", "pro", or "enterprise"

        Returns:
            max tokens allowed for that plan
        """
        limits = {
            "starter":    self.starter_max_tokens,
            "pro":        self.pro_max_tokens,
            "enterprise": self.enterprise_max_tokens,
        }
        return limits.get(plan.lower(), self.starter_max_tokens)


@lru_cache()
def get_settings() -> Settings:
    """
    Returns a cached singleton of Settings.
    lru_cache means .env is read only once at startup.
    """
    return Settings()


# single importable instance used across the entire app
settings = get_settings()