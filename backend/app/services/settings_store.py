import base64
import hashlib
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken

from ..config import get_settings
from ..store import Db

DEFAULT_MODELS = {"openai": "gpt-4o-mini", "anthropic": "claude-sonnet-5-5"}
DEFAULT_GAPS = [3, 5, 7]


def _fernet() -> Fernet:
    digest = hashlib.sha256(get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def get_value(db: Db, key: str) -> str | None:
    row = db.kv_get(key)
    if row is None:
        return None
    value, secret = row
    if secret:
        try:
            return _fernet().decrypt(value.encode()).decode()
        except InvalidToken:
            return None
    return value


def set_value(db: Db, key: str, value: str, secret: bool = False) -> None:
    db.kv_set(key, _fernet().encrypt(value.encode()).decode() if secret else value, secret)


def delete_value(db: Db, key: str) -> None:
    db.kv_del(key)


@dataclass
class EffectiveConfig:
    llm_provider: str
    llm_model: str
    llm_api_key: str
    apollo_api_key: str
    followup_gaps: list[int]
    invite_check_days: int
    closeout_days: int
    uses_server_key: bool = False  # true when a non-owner account is on the server's AI key (so the daily AI limit applies)
    has_own_key: bool = False  # the account saved its own key for the chosen provider
    ai_actions_limit: int | None = None  # per day; None means unlimited (owner, or the account's own key)
    linkedin_reads_limit: int | None = None  # per day; None means unlimited (owner)

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_provider and self.llm_api_key)


def _int(v: str | None, default: int) -> int:
    try:
        return int(v) if v else default
    except ValueError:
        return default


def effective(db: Db) -> EffectiveConfig:
    env = get_settings()
    user = db.get_user(db.require_uid())
    admin = bool(user and user.is_admin)
    own = {p: get_value(db, f"{p}_api_key") or "" for p in ("openai", "anthropic")}
    server = {"openai": env.openai_api_key, "anthropic": env.anthropic_api_key}
    keys = {p: own[p] or server[p] for p in own}
    provider = get_value(db, "llm_provider")
    if provider is None:
        provider = env.llm_provider
    if not provider:
        provider = next((p for p in ("openai", "anthropic") if keys[p]), "")
    own_key = bool(own.get(provider))
    # Someone on the server's key cannot pick a pricier model on the owner's bill; the model name is theirs only with their own key.
    chosen = get_value(db, "llm_model") if (own_key or admin) else ""
    model = chosen or env.llm_model or DEFAULT_MODELS.get(provider, "")

    gaps_raw = get_value(db, "followup_gaps")
    try:
        gaps = [int(x) for x in gaps_raw.split(",") if x.strip()] if gaps_raw else DEFAULT_GAPS
    except ValueError:
        gaps = DEFAULT_GAPS

    return EffectiveConfig(
        llm_provider=provider,
        llm_model=model,
        llm_api_key=keys.get(provider, ""),
        apollo_api_key=get_value(db, "apollo_api_key") or (env.apollo_api_key if admin else ""),
        followup_gaps=gaps or DEFAULT_GAPS,
        invite_check_days=_int(get_value(db, "invite_check_days"), 7),
        closeout_days=_int(get_value(db, "closeout_days"), 7),
        uses_server_key=bool(keys.get(provider)) and not own_key and not admin,
        has_own_key=own_key,
        ai_actions_limit=None if (admin or own_key) else max(0, env.ai_actions_per_day),
        linkedin_reads_limit=None if admin else max(0, env.linkedin_reads_per_day),
    )


def hint(secret: str) -> str:
    return f"••••{secret[-4:]}" if secret else ""
