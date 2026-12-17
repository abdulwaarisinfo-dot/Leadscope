"""One-time copy of the old SQL database (Postgres or SQLite) into MongoDB.

Runs at startup only when a legacy database URL is configured, MongoDB has no accounts yet and the copy has not
already been done. It reads with plain SELECTs and never changes the old database, so it can be re-run safely
(rows are upserted by id). Works on data from every earlier version: missing tables and columns are skipped.
If it fails, startup fails with the reason, so you never end up silently running on an empty database.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any

from pymongo.database import Database

from .config import get_settings
from .models import BusinessProfile, Lead, User

log = logging.getLogger(__name__)

JSON_COLUMNS = {"services", "icp", "analysis", "data"}
DATE_COLUMNS = {
    "created_at", "updated_at", "invite_sent_at", "accepted_at", "email_sent_at", "linkedin_message_sent_at",
    "last_touch_at", "replied_at", "call_booked_at", "lost_at", "snoozed_until", "next_action_at",
}


def _clean(row: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in row.items():
        if k in JSON_COLUMNS and isinstance(v, (str, bytes)):
            try:
                v = json.loads(v)
            except ValueError:
                v = None
        elif k in DATE_COLUMNS and isinstance(v, str):
            try:
                v = datetime.fromisoformat(v)
            except ValueError:
                v = None
        if isinstance(v, datetime) and v.tzinfo is not None:
            v = v.astimezone(timezone.utc).replace(tzinfo=None)
        out[k] = v
    return out


def _url(raw: str) -> str:
    if raw.startswith("postgres://"):
        return raw.replace("postgres://", "postgresql+psycopg://", 1)
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+psycopg://", 1)
    return raw


def import_legacy_sql(d: Database) -> dict[str, int] | None:
    raw = get_settings().legacy_database_url.strip()
    if not raw or d.meta.find_one({"_id": "legacy_import"}):
        return None
    if d.users.count_documents({}, limit=1) or d.leads.count_documents({}, limit=1):
        log.warning("Legacy database is configured but MongoDB already has data, so the copy was skipped.")
        return None

    from sqlalchemy import create_engine, inspect, text

    engine = create_engine(_url(raw))
    counts = {"users": 0, "profiles": 0, "leads": 0, "settings": 0}
    try:
        insp = inspect(engine)
        tables = set(insp.get_table_names())

        def rows(table: str) -> list[dict[str, Any]]:
            if table not in tables:
                return []
            with engine.connect() as conn:
                return [_clean(dict(r._mapping)) for r in conn.execute(text(f'SELECT * FROM "{table}"'))]

        for r in rows("users"):
            doc = {"_id": r["id"], **{k: r.get(k) for k in User.fields if k in r}}
            d.users.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            counts["users"] += 1

        for r in rows("business_profile"):
            doc = {"_id": r["id"], **{k: r[k] for k in BusinessProfile.fields if k in r}}
            doc.setdefault("user_id", 0)
            doc["user_id"] = doc["user_id"] or 0
            doc["services"] = doc.get("services") or []
            doc["icp"] = doc.get("icp") or {}
            existing = d.profiles.find_one({"user_id": doc["user_id"]})
            if existing and existing["_id"] != doc["_id"]:
                continue  # one profile per account; keep the first
            d.profiles.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            counts["profiles"] += 1

        acts: dict[int, list[dict]] = {}
        for r in rows("activities"):
            acts.setdefault(r["lead_id"], []).append(
                {"id": r["id"], "created_at": r.get("created_at"), "kind": r.get("kind", ""), "note": r.get("note") or ""}
            )
        chats: dict[int, list[dict]] = {}
        for r in rows("chat_messages"):
            chats.setdefault(r["lead_id"], []).append(
                {"id": r["id"], "created_at": r.get("created_at"), "role": r.get("role", "user"), "kind": r.get("kind") or "",
                 "content": r.get("content") or "", "data": r.get("data")}
            )
        for r in rows("leads"):
            doc = {"_id": r["id"], **{k: r[k] for k in Lead.fields if k in r}}
            doc["user_id"] = doc.get("user_id") or 0
            doc["activities"] = sorted(acts.get(r["id"], []), key=lambda a: a["id"], reverse=True)
            doc["chat"] = sorted(chats.get(r["id"], []), key=lambda m: m["id"])
            d.leads.replace_one({"_id": doc["_id"]}, doc, upsert=True)
            counts["leads"] += 1

        for r in rows("kv"):
            key, uid = r["key"], 0
            if key.startswith("u") and ":" in key and key[1 : key.index(":")].isdigit():
                uid, key = int(key[1 : key.index(":")]), key[key.index(":") + 1 :]
            d.settings.replace_one(
                {"user_id": uid, "key": key},
                {"user_id": uid, "key": key, "value": r.get("value") or "", "secret": bool(r.get("secret"))},
                upsert=True,
            )
            counts["settings"] += 1

        # Counters continue after the highest imported id.
        top = lambda coll, inner=None: max(  # noqa: E731
            [doc["_id"] for doc in coll.find({}, {"_id": 1})] + ([a["id"] for doc in coll.find({}, {inner: 1}) for a in doc.get(inner, [])] if inner else []) + [0]
        )
        for name, value in (
            ("users", top(d.users)),
            ("profiles", top(d.profiles)),
            ("leads", top(d.leads)),
            ("activities", top(d.leads, "activities")),
            ("chat", top(d.leads, "chat")),
        ):
            d.counters.update_one({"_id": name}, {"$max": {"seq": value}}, upsert=True)
        d.meta.replace_one({"_id": "legacy_import"}, {"_id": "legacy_import", "counts": counts, "at": datetime.now(timezone.utc).replace(tzinfo=None)}, upsert=True)
    except Exception as e:
        raise RuntimeError(
            f"Copying your old database into MongoDB failed: {e}. Nothing was changed in the old database. "
            "Fix the problem, or remove the DATABASE_URL / LEGACY_DATABASE_URL setting to start fresh."
        ) from e
    finally:
        engine.dispose()
    log.info("Copied legacy data into MongoDB: %s", counts)
    return counts
