"""The data layer: one MongoDB database, one Db object per request.

How isolation works. A Db is created for a signed-in account and carries that account's id. Every method that
touches leads, the profile or settings adds `user_id == uid` to its filter, and refuses to run without a uid, so
there is no query that can return another account's data. Updates and deletes repeat the filter.

How saving works. Objects you load are tracked. commit() writes only the fields that changed ($set), so a
background analysis and a user edit on the same lead do not overwrite each other's fields. New activities and
coach messages are appended with $push. Nothing here relies on multi-document transactions, so it runs on a
standalone MongoDB and on Atlas free tier alike.
"""

import logging
import re
import threading
from datetime import datetime, timezone
from typing import Any

from pymongo import ASCENDING, DESCENDING, MongoClient, ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from .config import get_settings
from .models import Activity, BusinessProfile, ChatMessage, Doc, Lead, User, utcnow

log = logging.getLogger(__name__)

MAX_ACTIVITIES = 300  # per lead, newest kept
MAX_CHAT = 400  # per lead, newest kept

_client: MongoClient | None = None
_lock = threading.Lock()


def get_database() -> Database:
    global _client
    cfg = get_settings()
    with _lock:
        if _client is None:
            if cfg.mongodb_uri.startswith("mongomock://"):  # in-memory stand-in, used by the tests only
                import mongomock

                _client = mongomock.MongoClient()
            else:
                _client = MongoClient(cfg.mongodb_uri, serverSelectionTimeoutMS=8000, appname="leadscope")
        return _client[cfg.mongodb_db]


def reset_client() -> None:
    global _client
    with _lock:
        _client = None


def ensure_indexes(d: Database) -> None:
    d.users.create_index("email", unique=True)
    d.profiles.create_index("user_id", unique=True)
    d.settings.create_index([("user_id", ASCENDING), ("key", ASCENDING)], unique=True)
    d.profile_cache.create_index([("user_id", ASCENDING), ("url", ASCENDING)], unique=True)
    d.usage.create_index("user_id")
    d.leads.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    d.leads.create_index([("user_id", ASCENDING), ("stage", ASCENDING)])
    d.leads.create_index([("user_id", ASCENDING), ("linkedin_url", ASCENDING)])
    d.leads.create_index([("user_id", ASCENDING), ("email", ASCENDING)])
    d.leads.create_index([("user_id", ASCENDING), ("next_action_at", ASCENDING)])
    d.leads.create_index([("user_id", ASCENDING), ("analysis_status", ASCENDING)])


def next_id(d: Database, name: str) -> int:
    """Atomic integer ids, so the API keeps its numeric ids."""
    for attempt in range(3):
        try:
            row = d.counters.find_one_and_update({"_id": name}, {"$inc": {"seq": 1}}, upsert=True, return_document=ReturnDocument.AFTER)
            return int(row["seq"])
        except DuplicateKeyError:  # two first callers raced to create the counter; the next try just increments
            if attempt == 2:
                raise
    raise RuntimeError("unreachable")


def _is_id_clash(e: DuplicateKeyError) -> bool:
    return "index: _id_" in str(e)  # MongoDB names the index in the message, for example "... index: _id_ dup key: ..."


def _utc_day() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Db:
    def __init__(self, database: Database, uid: int | None = None) -> None:
        self.d = database
        self.uid = uid
        self._new: list[Doc] = []
        self._tracked: dict[tuple[str, int], Doc] = {}
        self._deleted: list[Doc] = []
        self._kv: dict[str, tuple[str, bool] | None] = {}  # queued setting changes; None = delete

    # ------------------------------------------------------------------ scope
    def require_uid(self) -> int:
        if self.uid is None:
            raise RuntimeError("This database handle has no account scope.")
        return self.uid

    def _scoped(self, filt: dict[str, Any] | None = None) -> dict[str, Any]:
        return {**(filt or {}), "user_id": self.require_uid()}

    # ------------------------------------------------------------- tracking
    def _track(self, obj: Doc) -> Doc:
        existing = self._tracked.get((obj.collection, obj.id))
        if existing is not None:
            return existing  # keep the caller's unsaved changes, like an identity map
        self._tracked[(obj.collection, obj.id)] = obj
        return obj

    def _load(self, cls: type[Doc], doc: dict[str, Any] | None):
        if doc is None:
            return None
        existing = self._tracked.get((cls.collection, doc["_id"]))
        return existing if existing is not None else self._track(cls.from_doc(doc))

    def add(self, obj: Doc) -> None:
        self._new.append(obj)

    def delete(self, obj: Doc) -> None:
        if obj in self._new:
            self._new.remove(obj)
            return
        self._deleted.append(obj)

    def refresh(self, obj: Doc) -> None:
        doc = self.d[obj.collection].find_one({"_id": obj.id})
        if doc is not None:
            obj.load_from(doc)

    def rollback(self) -> None:
        self._new.clear()
        self._deleted.clear()
        self._kv.clear()
        self._tracked.clear()

    # ------------------------------------------------------------- writing
    def flush(self) -> None:
        pending, self._new = self._new, []
        for obj in pending:
            if isinstance(obj, (Lead, BusinessProfile)) and self.uid is not None:
                obj.user_id = self.uid
            for attempt in range(5):
                obj.id = next_id(self.d, obj.collection)
                try:
                    self.d[obj.collection].insert_one(obj.to_doc())
                    break
                except DuplicateKeyError as e:
                    if _is_id_clash(e) and attempt < 4:
                        continue  # the counter was behind the stored ids; take the next number
                    obj.id = None  # not stored (for example a second account with the same email)
                    raise
            if isinstance(obj, Lead):
                obj._new_activities, obj._new_chat = [], []
            obj.mark_clean()
            self._track(obj)

    def commit(self) -> None:
        self.flush()
        deleted_keys = {(o.collection, o.id) for o in self._deleted}
        for (coll, oid), obj in list(self._tracked.items()):
            if (coll, oid) in deleted_keys:
                continue
            self._save(obj)
        for obj in self._deleted:
            filt: dict[str, Any] = {"_id": obj.id}
            if isinstance(obj, (Lead, BusinessProfile)):
                filt["user_id"] = obj.user_id
            self.d[obj.collection].delete_one(filt)
            self._tracked.pop((obj.collection, obj.id), None)
        self._deleted.clear()
        self._flush_kv()

    def _save(self, obj: Doc) -> None:
        changes = obj.changes()
        ops: dict[str, Any] = {}
        stamp = None
        if changes:
            if "updated_at" in obj.fields and "updated_at" not in changes:
                changes["updated_at"] = utcnow()
            ops["$set"] = changes
            stamp = changes.get("updated_at")
        push: dict[str, Any] = {}
        if isinstance(obj, Lead):
            if obj._clear_chat:
                ops.setdefault("$set", {})["chat"] = []
            if obj._new_activities:
                push["activities"] = {"$each": [a.to_doc() for a in obj._new_activities], "$position": 0, "$slice": MAX_ACTIVITIES}
            if obj._new_chat:
                push["chat"] = {"$each": [m.to_doc() for m in obj._new_chat], "$slice": -MAX_CHAT}
        if push and "chat" in push and "chat" in ops.get("$set", {}):
            # Clearing and appending in one commit: set the list to the new messages instead of two ops on one path.
            ops["$set"]["chat"] = [m.to_doc() for m in obj._new_chat]
            del push["chat"]
        if push:
            ops["$push"] = push
        if not ops:
            return
        filt: dict[str, Any] = {"_id": obj.id}
        if isinstance(obj, (Lead, BusinessProfile)):
            filt["user_id"] = obj.user_id
        self.d[obj.collection].update_one(filt, ops)
        if isinstance(obj, Lead):
            obj._new_activities, obj._new_chat, obj._clear_chat = [], [], False
        if stamp is not None:
            obj.updated_at = stamp
        obj.mark_clean()

    # --------------------------------------------------------------- users
    def get_user(self, user_id: int | None) -> User | None:
        if not user_id:
            return None
        return self._load(User, self.d.users.find_one({"_id": user_id}))

    def find_user_by_email(self, email: str) -> User | None:
        return self._load(User, self.d.users.find_one({"email": email}))

    def count_users(self) -> int:
        return self.d.users.count_documents({})

    def first_user_id(self) -> int | None:
        row = self.d.users.find_one({}, {"_id": 1}, sort=[("_id", ASCENDING)])
        return row["_id"] if row else None

    # ---- daily usage (what the server pays for), one document per account per UTC day ----

    def usage_reserve(self, kind: str, limit: int) -> bool:
        """Take one unit of today's allowance, atomically. False when the allowance is used up. Parallel calls cannot overshoot."""
        uid = self.require_uid()
        if limit <= 0:
            return False
        day = _utc_day()
        try:
            self.d.usage.find_one_and_update(
                {"_id": f"{uid}:{day}", "$or": [{kind: {"$lt": limit}}, {kind: {"$exists": False}}]},
                {"$inc": {kind: 1}, "$setOnInsert": {"user_id": uid, "day": day}},
                upsert=True,
            )
            return True
        except DuplicateKeyError:  # today's document exists and the counter is at the limit
            return False

    def usage_refund(self, kind: str) -> None:
        uid = self.require_uid()
        self.d.usage.update_one({"_id": f"{uid}:{_utc_day()}", kind: {"$gt": 0}}, {"$inc": {kind: -1}})

    def profile_cache_get(self, url: str) -> dict | None:
        row = self.d.profile_cache.find_one({"user_id": self.require_uid(), "url": url})
        return row.get("data") if row else None

    def profile_cache_put(self, url: str, data: dict) -> None:
        uid = self.require_uid()
        self.d.profile_cache.update_one({"user_id": uid, "url": url}, {"$set": {"data": data, "at": utcnow()}}, upsert=True)

    def usage_today(self) -> dict:
        uid = self.require_uid()
        return self.d.usage.find_one({"_id": f"{uid}:{_utc_day()}"}) or {}

    def delete_account(self, user_id: int) -> None:
        self.d.leads.delete_many({"user_id": user_id})
        self.d.profiles.delete_many({"user_id": user_id})
        self.d.settings.delete_many({"user_id": user_id})
        self.d.usage.delete_many({"user_id": user_id})
        self.d.profile_cache.delete_many({"user_id": user_id})
        self.d.users.delete_one({"_id": user_id})
        for key in [k for k in self._tracked if k[0] == "users" and k[1] == user_id]:
            self._tracked.pop(key)

    # ------------------------------------------------- data from before accounts
    def has_legacy_data(self) -> bool:
        return bool(self.d.leads.count_documents({"user_id": 0}, limit=1) or self.d.profiles.count_documents({"user_id": 0}, limit=1))

    def adopt_legacy(self, user_id: int, legacy_keys: tuple[str, ...]) -> None:
        self.d.leads.update_many({"user_id": 0}, {"$set": {"user_id": user_id}})
        if not self.d.profiles.find_one({"user_id": user_id}):
            self.d.profiles.update_many({"user_id": 0}, {"$set": {"user_id": user_id}})
        for row in list(self.d.settings.find({"user_id": 0, "key": {"$in": list(legacy_keys)}})):
            if not self.d.settings.find_one({"user_id": user_id, "key": row["key"]}):
                self.d.settings.update_one({"_id": row["_id"]}, {"$set": {"user_id": user_id}})

    # ------------------------------------------------------------- profile
    def get_or_create_profile(self) -> BusinessProfile:
        uid = self.require_uid()
        doc = self.d.profiles.find_one({"user_id": uid})
        for _ in range(5):
            if doc is not None:
                break
            fresh = BusinessProfile(user_id=uid)
            fresh.id = next_id(self.d, "profiles")
            try:
                self.d.profiles.insert_one(fresh.to_doc())
            except DuplicateKeyError:  # another request created it first, or the counter was behind the stored ids
                pass
            doc = self.d.profiles.find_one({"user_id": uid})
        return self._load(BusinessProfile, doc)

    # --------------------------------------------------------------- leads
    def get_lead(self, lead_id: int) -> Lead | None:
        return self._load(Lead, self.d.leads.find_one(self._scoped({"_id": lead_id})))

    def system_get_lead(self, lead_id: int) -> Lead | None:
        """Unscoped lookup for the background worker, which only has a lead id and takes the owner from the lead."""
        return self._load(Lead, self.d.leads.find_one({"_id": lead_id}))

    def find_leads(self, filt: dict[str, Any] | None = None, sort: list[tuple[str, int]] | None = None, limit: int = 0) -> list[Lead]:
        cur = self.d.leads.find(self._scoped(filt))
        if sort:
            cur = cur.sort(sort)
        if limit:
            cur = cur.limit(limit)
        return [self._load(Lead, doc) for doc in cur]

    def search_leads(self, q: str = "", stage: str = "", limit: int = 500) -> list[Lead]:
        filt: dict[str, Any] = {}
        if stage:
            filt["stage"] = stage
        if q.strip():
            rx = {"$regex": re.escape(q.strip()), "$options": "i"}
            filt["$or"] = [{"full_name": rx}, {"company_name": rx}, {"email": rx}, {"job_title": rx}]
        return self.find_leads(filt, sort=[("created_at", DESCENDING), ("_id", DESCENDING)], limit=limit)

    def find_duplicate(self, linkedin_url: str, email: str) -> Lead | None:
        conds = []
        if linkedin_url:
            conds.append({"linkedin_url": linkedin_url})
        if email:
            conds.append({"email": email})
        if not conds:
            return None
        found = self.find_leads({"$or": conds}, sort=[("_id", ASCENDING)], limit=1)
        return found[0] if found else None

    def count_leads(self) -> int:
        return self.d.leads.count_documents(self._scoped())

    # ---------------------------------------------- activities and coach chat
    def log(self, lead: Lead, kind: str, note: str = "") -> Activity:
        act = Activity(next_id(self.d, "activities"), kind, note)
        lead.activities.insert(0, act)
        lead.activities = lead.activities[:MAX_ACTIVITIES]
        lead._new_activities.append(act)
        return act

    def add_chat(self, lead: Lead, role: str, kind: str, content: str, data: dict | None = None) -> ChatMessage:
        msg = ChatMessage(next_id(self.d, "chat"), role, kind, content, data)
        lead.chat.append(msg)
        lead.chat = lead.chat[-MAX_CHAT:]
        lead._new_chat.append(msg)
        return msg

    def clear_chat(self, lead: Lead) -> None:
        lead.chat = []
        lead._new_chat = []
        lead._clear_chat = True

    # ------------------------------------------------------------ settings
    def kv_get(self, key: str) -> tuple[str, bool] | None:
        if key in self._kv:
            return self._kv[key]
        row = self.d.settings.find_one({"user_id": self.require_uid(), "key": key})
        return (row["value"], bool(row.get("secret"))) if row else None

    def kv_set(self, key: str, value: str, secret: bool = False) -> None:
        self.require_uid()
        self._kv[key] = (value, secret)

    def kv_del(self, key: str) -> None:
        self.require_uid()
        self._kv[key] = None

    def _flush_kv(self) -> None:
        pending, self._kv = self._kv, {}
        for key, val in pending.items():
            filt = {"user_id": self.require_uid(), "key": key}
            if val is None:
                self.d.settings.delete_one(filt)
            else:
                try:
                    self.d.settings.update_one(filt, {"$set": {"value": val[0], "secret": val[1]}}, upsert=True)
                except DuplicateKeyError:  # concurrent first write of the same setting: the row exists now
                    self.d.settings.update_one(filt, {"$set": {"value": val[0], "secret": val[1]}})
