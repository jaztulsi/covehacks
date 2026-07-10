"""Single source of env config (pydantic-settings)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="MIRA_", extra="ignore")

    env: str = "dev"
    log_level: str = "INFO"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    planner_max_tool_rounds: int = 3
    database_url: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    jobs_webhook_secret: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()
