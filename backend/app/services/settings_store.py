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
    uses_server_key: bool = False  # true when the account is spending the server's free credits
    credits_left: int | None = None  # None means unlimited or not applicable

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
    credits_left = None if admin else max(0, env.free_credits - (user.credits_used if user else 0))
    server_ok = admin or bool(credits_left)

    own = {p: get_value(db, f"{p}_api_key") or "" for p in ("openai", "anthropic")}
    server = {"openai": env.openai_api_key, "anthropic": env.anthropic_api_key} if server_ok else {"openai": "", "anthropic": ""}
    keys = {p: own[p] or server[p] for p in own}
    provider = get_value(db, "llm_provider")
    if provider is None:
        provider = env.llm_provider if server_ok else ""
    if not provider:
        provider = next((p for p in ("openai", "anthropic") if keys[p]), "")
    model = get_value(db, "llm_model") or (env.llm_model if server_ok else "") or DEFAULT_MODELS.get(provider, "")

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
        uses_server_key=bool(keys.get(provider)) and not own.get(provider) and not admin,
        credits_left=credits_left,
    )


def charge(db: Db, cfg: EffectiveConfig) -> None:
    """Count one AI call against the free credits when the server's key paid for it. Atomic, so parallel calls all count."""
    if cfg.uses_server_key:
        db.inc_credits(db.require_uid())
        user = db.get_user(db.require_uid())
        if user is not None:
            db.refresh(user)


def hint(secret: str) -> str:
    return f"••••{secret[-4:]}" if secret else ""
