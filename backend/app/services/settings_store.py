import base64
import hashlib
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import KV

DEFAULT_MODELS = {"openai": "gpt-4o-mini", "anthropic": "claude-sonnet-5-5"}
DEFAULT_GAPS = [3, 5, 7]


def _fernet() -> Fernet:
    digest = hashlib.sha256(get_settings().secret_key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def get_value(db: Session, key: str) -> str | None:
    row = db.get(KV, key)
    if row is None:
        return None
    if row.secret:
        try:
            return _fernet().decrypt(row.value.encode()).decode()
        except InvalidToken:
            return None
    return row.value


def set_value(db: Session, key: str, value: str, secret: bool = False) -> None:
    stored = _fernet().encrypt(value.encode()).decode() if secret else value
    row = db.get(KV, key)
    if row is None:
        db.add(KV(key=key, value=stored, secret=secret))
    else:
        row.value, row.secret = stored, secret


def delete_value(db: Session, key: str) -> None:
    row = db.get(KV, key)
    if row is not None:
        db.delete(row)


@dataclass
class EffectiveConfig:
    llm_provider: str
    llm_model: str
    llm_api_key: str
    apollo_api_key: str
    followup_gaps: list[int]
    invite_check_days: int
    closeout_days: int

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_provider and self.llm_api_key)


def _int(v: str | None, default: int) -> int:
    try:
        return int(v) if v else default
    except ValueError:
        return default


def effective(db: Session) -> EffectiveConfig:
    env = get_settings()
    keys = {
        "openai": get_value(db, "openai_api_key") or env.openai_api_key,
        "anthropic": get_value(db, "anthropic_api_key") or env.anthropic_api_key,
    }
    provider = get_value(db, "llm_provider")
    if provider is None:
        provider = env.llm_provider
    if not provider:
        provider = next((p for p in ("openai", "anthropic") if keys[p]), "")
    model = get_value(db, "llm_model") or env.llm_model or DEFAULT_MODELS.get(provider, "")

    gaps_raw = get_value(db, "followup_gaps")
    try:
        gaps = [int(x) for x in gaps_raw.split(",") if x.strip()] if gaps_raw else DEFAULT_GAPS
    except ValueError:
        gaps = DEFAULT_GAPS

    return EffectiveConfig(
        llm_provider=provider,
        llm_model=model,
        llm_api_key=keys.get(provider, ""),
        apollo_api_key=get_value(db, "apollo_api_key") or env.apollo_api_key,
        followup_gaps=gaps or DEFAULT_GAPS,
        invite_check_days=_int(get_value(db, "invite_check_days"), 7),
        closeout_days=_int(get_value(db, "closeout_days"), 7),
    )


def hint(secret: str) -> str:
    return f"••••{secret[-4:]}" if secret else ""
