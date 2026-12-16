from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment configuration. Everything here can be left at its default for local use."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./leadscope.db"
    secret_key: str = "dev-insecure-change-me"
    # When empty, the app is open (fine for local use). Set it before exposing the app to the internet.
    app_password: str = ""
    cookie_secure: bool = False
    session_days: int = 30
    # Anyone can create an account unless this is false.
    signup_open: bool = True
    # How many AI calls a non-admin account may make on the server's own AI key before it must add its own. 0 = none.
    free_credits: int = 0

    # Optional defaults. They can also be entered in the Settings screen, which takes priority.
    llm_provider: str = ""  # "openai" | "anthropic" | "" (demo mode)
    llm_model: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    apollo_api_key: str = ""

    # Run analysis in the request instead of a background worker (used by tests).
    analyze_inline: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
