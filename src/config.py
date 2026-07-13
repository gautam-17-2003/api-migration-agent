"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the API Migration Agent.

    All values are loaded from environment variables or a .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # --- LLM ---
    google_api_key: str
    gemini_model: str = "gemini-2.0-flash"

    # --- GitHub ---
    github_token: str
    github_webhook_secret: str = ""

    # --- Sandbox ---
    max_iterations: int = 5
    sandbox_image: str = "migration-sandbox:latest"
    sandbox_memory_limit: str = "2g"
    sandbox_cpu_quota: int = 200_000  # Docker CPU quota (microseconds per period)
    sandbox_timeout: int = 300  # seconds

    # --- PostgreSQL ---
    postgres_uri: str = "postgresql://migration_agent:password@localhost:5432/migration_agent_db"

    # --- Gmail ---
    gmail_sender: str = ""
    gmail_app_password: str = ""
    gmail_recipient: str = ""

    # --- General ---
    log_level: str = "INFO"
    workspace_base_dir: str = "workspaces"


@lru_cache
def get_settings() -> Settings:
    """Return a cached singleton of the application settings."""
    return Settings()
