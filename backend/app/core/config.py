"""
Twelve-Factor environment-based configuration for SignalScope Backend & AI.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    APP_NAME: str = "SignalScope: Pharmacovigilance Adverse Event Triage"
    APP_VERSION: str = "1.0.0"

    DATABASE_URL: str = "postgresql+psycopg://signalscope:changeme_local_dev_only@localhost:5432/signalscope_db"

    JWT_SECRET_KEY: str = "replace_with_32_char_random_hex_string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 120

    LLM_PROVIDER: str = "ollama"
    LLM_BASE_URL: str = "http://localhost:11434"
    LLM_MODEL: str = "qwen2.5:3b"
    LLM_TIMEOUT_SECONDS: int = 45
    AGENT_MAX_STEPS: int = 6

    EMBEDDING_MODEL_NAME: str = "sentence-transformers/all-MiniLM-L6-v2"
    EMBEDDING_DIMENSION: int = 384

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"


settings = Settings()
