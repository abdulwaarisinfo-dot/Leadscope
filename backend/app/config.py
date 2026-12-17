from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment configuration. Everything here can be left at its default for local use."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # MongoDB connection string (an Atlas "mongodb+srv://..." string works) and database name.
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "leadscope"
    # Optional: the old SQL database (Postgres or SQLite) from before the MongoDB move. When set and MongoDB is
    # still empty, its data is copied over once at startup. DATABASE_URL is accepted too so an existing deploy needs no new variable.
    legacy_database_url: str = Field(default="", validation_alias=AliasChoices("LEGACY_DATABASE_URL", "DATABASE_URL"))
    secret_key: str = "dev-insecure-change-me"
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

    # Optional LinkedIn profile reading through Apify (server secrets; owner account only; never shown in the app).
    # The Actor needs a logged-in LinkedIn session, so APIFY_LINKEDIN_COOKIES must be the JSON cookie list you export yourself.
    apify_api_token: str = ""
    apify_actor_id: str = "curious_coder/linkedin-profile-scraper"
    apify_linkedin_cookies: str = ""
    apify_user_agent: str = ""
    apify_proxy_country: str = ""  # e.g. "US": the country you are logged into LinkedIn from
    apify_timeout_seconds: int = 240

    # Run analysis in the request instead of a background worker (used by tests).
    analyze_inline: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
