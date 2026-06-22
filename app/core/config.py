"""
Centralized application configuration.

Every setting the app needs comes from environment variables (set via .env
in development, or real env vars in production/Docker). Nothing else in the
codebase should call os.environ directly -- import `settings` from here instead.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # --- App ---
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"

    # --- Database ---
    DATABASE_URL: str
    DATABASE_URL_SYNC: str

    # --- Redis / Celery ---
    REDIS_URL: str
    CELERY_BROKER_URL: str
    CELERY_RESULT_BACKEND: str

    # --- Gemini LLM ---
    GEMINI_API_KEY: str
    GEMINI_MODEL: str = "gemini-2.5-flash"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


# Singleton -- import this everywhere, never instantiate Settings() elsewhere.
settings = Settings()
