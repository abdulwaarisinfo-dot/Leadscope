"""Documents stored in MongoDB.

These are plain objects, not an ORM: the field lists below are the whole schema. A document that is missing a
field (written by an older version) simply loads with that field's default, so adding a field never needs a
migration. All timestamps are naive UTC.

Collections: users, profiles (one per account), leads (activities and coach chat are embedded in the lead),
settings (one row per account and key), counters (integer ids), meta.
"""

from collections.abc import Callable
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _none() -> None:
    return None


class Doc:
    collection = ""
    fields: dict[str, Callable[[], Any]] = {}

    def __init__(self, **values: Any) -> None:
        self.id: int | None = None
        for name, default in self.fields.items():
            setattr(self, name, default())
        for name, value in values.items():
            if name not in self.fields and name != "id":
                raise TypeError(f"{type(self).__name__} has no field {name!r}")
            setattr(self, name, value)
        self._snap: dict[str, Any] | None = None  # field values as last stored; None until stored

    # -- storage -----------------------------------------------------------
    def values(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.fields}

    def to_doc(self) -> dict[str, Any]:
        return {"_id": self.id, **self.values()}

    @classmethod
    def from_doc(cls, doc: dict[str, Any]):
        obj = cls()
        obj.id = doc["_id"]
        for name in cls.fields:
            if name in doc:
                setattr(obj, name, doc[name])
        obj.mark_clean()
        return obj

    def mark_clean(self) -> None:
        self._snap = deepcopy(self.values())

    def changes(self) -> dict[str, Any]:
        if self._snap is None:
            return {}
        return {name: value for name, value in self.values().items() if value != self._snap.get(name)}

    def load_from(self, doc: dict[str, Any]) -> None:
        for name in self.fields:
            if name in doc:
                setattr(self, name, doc[name])
        self.mark_clean()


class User(Doc):
    collection = "users"
    fields = {
        "email": str,
        "name": str,
        "password_hash": str,
        "is_admin": bool,
        "credits_used": int,
        "created_at": utcnow,
    }


class BusinessProfile(Doc):
    """One per account. user_id 0 means data from before accounts existed (claimed by the first signup)."""

    collection = "profiles"
    fields = {
        "user_id": int,
        "business_name": str,
        "website_url": str,
        "sender_name": str,
        "what_we_do": str,
        "services": list,
        "offer_notes": str,
        "tone": lambda: "Direct, warm, short. No hype.",
        "icp": dict,
        "onboarded": bool,
        # Outreach playbook: the template every first message follows, sender details and pricing rules.
        "outreach_template": str,
        "sender_title": str,
        "whatsapp": str,
        "booking_url": str,
        "video_url": str,
        "postal_address": str,
        "pricing_notes": str,
        "playbook_notes": str,
        "updated_at": utcnow,
    }


class Activity:
    def __init__(self, id: int, kind: str, note: str = "", created_at: datetime | None = None) -> None:
        self.id, self.kind, self.note, self.created_at = id, kind, note, created_at or utcnow()

    def to_doc(self) -> dict[str, Any]:
        return {"id": self.id, "created_at": self.created_at, "kind": self.kind, "note": self.note}

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> "Activity":
        return cls(d["id"], d.get("kind", ""), d.get("note", ""), d.get("created_at"))


class ChatMessage:
    """One turn of the reply coach. Roles: user (kind client_reply or question) and assistant."""

    def __init__(self, id: int, role: str, kind: str = "", content: str = "", data: dict | None = None, created_at: datetime | None = None) -> None:
        self.id, self.role, self.kind, self.content, self.data = id, role, kind, content, data
        self.created_at = created_at or utcnow()

    def to_doc(self) -> dict[str, Any]:
        return {"id": self.id, "created_at": self.created_at, "role": self.role, "kind": self.kind, "content": self.content, "data": self.data}

    @classmethod
    def from_doc(cls, d: dict[str, Any]) -> "ChatMessage":
        return cls(d["id"], d.get("role", "user"), d.get("kind", ""), d.get("content", ""), d.get("data"), d.get("created_at"))


class Lead(Doc):
    collection = "leads"
    fields = {
        "user_id": int,
        "created_at": utcnow,
        "updated_at": utcnow,
        # Identity
        "full_name": str,
        "job_title": str,
        "company_name": str,
        "employment": str,
        "company_website": str,
        "linkedin_url": str,
        "location": str,
        # Contact
        "email": str,
        "phone": str,
        "enrich_status": lambda: "none",  # none|found|not_found|failed
        "want_enrich": bool,
        # Source material
        "source": lambda: "paste",  # paste|csv|manual
        "profile_text": str,
        "profile_data": _none,  # what Apify returned for this profile (normalized), when it was read automatically
        "notes": str,
        # The user's own verdict on the AI's score ("high" = scored too high, "right", "low"), used to calibrate later analyses.
        "fit_feedback": str,
        "fit_feedback_note": str,
        # Analysis
        "analysis": _none,
        "analysis_status": lambda: "none",  # none|running|done|failed
        "analysis_error": str,
        # Pipeline facts. Stage and next action are derived from these (see services/pipeline.py).
        "invite_sent_at": _none,
        "accepted_at": _none,
        "email_sent_at": _none,
        "linkedin_message_sent_at": _none,
        "last_touch_at": _none,
        "followups_sent": int,
        "replied_at": _none,
        "call_booked_at": _none,
        "lost_at": _none,
        "snoozed_until": _none,
        # Derived and stored so the queue can be sorted and filtered by the database.
        "stage": lambda: "new",
        "next_action": _none,
        "next_action_at": _none,
    }

    def __init__(self, **values: Any) -> None:
        super().__init__(**values)
        self.activities: list[Activity] = []  # newest first
        self.chat: list[ChatMessage] = []  # oldest first
        self._new_activities: list[Activity] = []
        self._new_chat: list[ChatMessage] = []
        self._clear_chat = False

    def to_doc(self) -> dict[str, Any]:
        return {
            **super().to_doc(),
            "activities": [a.to_doc() for a in self.activities],
            "chat": [m.to_doc() for m in self.chat],
        }

    @classmethod
    def from_doc(cls, doc: dict[str, Any]) -> "Lead":
        obj = super().from_doc(doc)
        obj.activities = [Activity.from_doc(a) for a in doc.get("activities", [])]
        obj.chat = [ChatMessage.from_doc(m) for m in doc.get("chat", [])]
        return obj

    def load_from(self, doc: dict[str, Any]) -> None:
        super().load_from(doc)
        self.activities = [Activity.from_doc(a) for a in doc.get("activities", [])]
        self.chat = [ChatMessage.from_doc(m) for m in doc.get("chat", [])]
        self._new_activities, self._new_chat, self._clear_chat = [], [], False
