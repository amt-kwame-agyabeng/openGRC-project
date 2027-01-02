from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or a local .env file."""

    APP_NAME: str = "OpenGRC AI Microservice"
    APP_VERSION: str = "0.1.0"

    AI_ENABLED: bool = True
    INTERNAL_API_KEY: str = ""
    DJANGO_WEBHOOK_URL: str = "http://localhost:8000/api/webhooks/ai/"

    LLM_API_KEY: str = ""
    LLM_API_BASE_URL: str = "https://api.openai.com/v1/chat/completions"
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_RESPONSE_FORMAT_MODE: Literal["json_schema", "json_object"] = "json_schema"
    LLM_MAX_RETRIES: int = 1
    REQUEST_TIMEOUT_SECONDS: float = 30.0

    MAX_CONTEXT_CHARS: int = 24000
    MAX_CONVERSATION_TURNS: int = 6
    SKIP_WEBHOOK: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
