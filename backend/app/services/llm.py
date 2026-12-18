"""Thin JSON-only client for OpenAI and Anthropic. No SDKs, so there is nothing to keep in sync."""

import json
import re

import httpx

from ..store import Db
from .settings_store import EffectiveConfig


class LLMError(Exception):
    pass


LIMIT_MESSAGE = "Daily limit reached. Try again tomorrow."


class LimitReached(LLMError):
    """The account used up today's allowance of something the server pays for."""


def reserve_ai(db: Db, cfg: EffectiveConfig) -> None:
    """Take one of today's AI actions before calling the AI, when the server's key pays (not for the owner or an account's own
    key). Atomic, so parallel calls cannot overshoot. Not handed back when the call fails: the provider may have billed it.
    Raises LimitReached at the limit."""
    if not cfg.uses_server_key or cfg.ai_actions_limit is None:
        return
    if not db.usage_reserve("ai_actions", cfg.ai_actions_limit):
        raise LimitReached(LIMIT_MESSAGE)


def _extract_json(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("The AI did not return JSON.")
    try:
        return json.loads(text[start : end + 1])
    except json.JSONDecodeError as e:
        raise LLMError("The AI returned malformed JSON.") from e


def _explain(resp: httpx.Response, provider: str) -> LLMError:
    detail = ""
    try:
        err = resp.json().get("error", {})
        detail = err.get("message", "") if isinstance(err, dict) else str(err)
    except Exception:
        pass
    if resp.status_code in (401, 403):
        return LLMError(f"{provider} rejected the API key. Check it in Settings.")
    if resp.status_code == 404:
        return LLMError(f"{provider} does not know that model name. Check the model in Settings.")
    if resp.status_code == 429:
        return LLMError(f"{provider} rate limit or quota reached. {detail}".strip())
    return LLMError(f"{provider} error {resp.status_code}. {detail}".strip())


def generate_json(cfg: EffectiveConfig, system: str, user: str) -> dict:
    if not cfg.llm_configured:
        raise LLMError("No AI key is configured.")
    try:
        if cfg.llm_provider == "openai":
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {cfg.llm_api_key}"},
                json={
                    "model": cfg.llm_model,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "response_format": {"type": "json_object"},
                },
                timeout=120,
            )
            if resp.status_code >= 400:
                raise _explain(resp, "OpenAI")
            return _extract_json(resp.json()["choices"][0]["message"]["content"])
        if cfg.llm_provider == "anthropic":
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": cfg.llm_api_key, "anthropic-version": "2023-06-01"},
                json={
                    "model": cfg.llm_model,
                    "max_tokens": 4096,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=120,
            )
            if resp.status_code >= 400:
                raise _explain(resp, "Anthropic")
            blocks = resp.json().get("content", [])
            return _extract_json("".join(b.get("text", "") for b in blocks if b.get("type") == "text"))
    except httpx.HTTPError as e:
        raise LLMError("Could not reach the AI provider. Check your connection and try again.") from e
    raise LLMError(f"Unknown AI provider: {cfg.llm_provider}")


def generate_text(cfg: EffectiveConfig, system: str, messages: list[dict], max_tokens: int = 2000) -> str:
    """Multi-turn chat, plain text out. messages alternate user/assistant and start with a user turn."""
    if not cfg.llm_configured:
        raise LLMError("No AI key is configured.")
    try:
        if cfg.llm_provider == "openai":
            resp = httpx.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {cfg.llm_api_key}"},
                json={"model": cfg.llm_model, "messages": [{"role": "system", "content": system}, *messages], "max_completion_tokens": max_tokens},
                timeout=120,
            )
            if resp.status_code >= 400:
                raise _explain(resp, "OpenAI")
            return (resp.json()["choices"][0]["message"]["content"] or "").strip()
        if cfg.llm_provider == "anthropic":
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": cfg.llm_api_key, "anthropic-version": "2023-06-01"},
                json={"model": cfg.llm_model, "max_tokens": max_tokens, "system": system, "messages": messages},
                timeout=120,
            )
            if resp.status_code >= 400:
                raise _explain(resp, "Anthropic")
            blocks = resp.json().get("content", [])
            return "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
    except httpx.HTTPError as e:
        raise LLMError("Could not reach the AI provider. Check your connection and try again.") from e
    raise LLMError(f"Unknown AI provider: {cfg.llm_provider}")
