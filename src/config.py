"""Configuration loading for Nirnay."""

from dataclasses import dataclass
import os

from dotenv import load_dotenv


@dataclass(frozen=True)
class Settings:
    """Runtime settings loaded from environment variables."""

    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-5-5"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    db_path: str = "nirnay.db"
    llm_timeout_seconds: float = 15.0
    confidence_threshold: float = 0.65
    default_domain: str = "loans"


def load_settings() -> Settings:
    """Load settings from `.env` (if present) and environment variables."""
    load_dotenv()
    defaults = Settings()
    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY") or defaults.anthropic_api_key,
        claude_model=os.getenv("CLAUDE_MODEL") or defaults.claude_model,
        gemini_api_key=os.getenv("GEMINI_API_KEY") or defaults.gemini_api_key,
        gemini_model=os.getenv("GEMINI_MODEL") or defaults.gemini_model,
        db_path=os.getenv("NIRNAY_DB_PATH") or defaults.db_path,
        llm_timeout_seconds=float(
            os.getenv("LLM_TIMEOUT_SECONDS") or defaults.llm_timeout_seconds
        ),
        confidence_threshold=float(
            os.getenv("CONFIDENCE_THRESHOLD") or defaults.confidence_threshold
        ),
        default_domain=os.getenv("DEFAULT_DOMAIN") or defaults.default_domain,
    )
