from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Naive UTC timestamps everywhere, so SQLite and Postgres behave the same."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    credits_used: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class KV(Base):
    """Small key/value store for app settings. Secret values are stored encrypted."""

    __tablename__ = "kv"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    secret: Mapped[bool] = mapped_column(Boolean, default=False)


class BusinessProfile(Base):
    """One row per account. user_id 0 means data from before accounts existed (adopted by the first signup)."""

    __tablename__ = "business_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    business_name: Mapped[str] = mapped_column(String(200), default="")
    website_url: Mapped[str] = mapped_column(String(500), default="")
    sender_name: Mapped[str] = mapped_column(String(200), default="")
    what_we_do: Mapped[str] = mapped_column(Text, default="")
    services: Mapped[list] = mapped_column(JSON, default=list)
    offer_notes: Mapped[str] = mapped_column(Text, default="")
    tone: Mapped[str] = mapped_column(String(300), default="Direct, warm, short. No hype.")
    icp: Mapped[dict] = mapped_column(JSON, default=dict)
    onboarded: Mapped[bool] = mapped_column(Boolean, default=False)
    # Outreach playbook: the template every first message follows, sender details and pricing rules.
    outreach_template: Mapped[str] = mapped_column(Text, default="")
    sender_title: Mapped[str] = mapped_column(String(200), default="")
    whatsapp: Mapped[str] = mapped_column(String(80), default="")
    booking_url: Mapped[str] = mapped_column(String(500), default="")
    video_url: Mapped[str] = mapped_column(String(500), default="")
    postal_address: Mapped[str] = mapped_column(String(400), default="")
    pricing_notes: Mapped[str] = mapped_column(Text, default="")
    playbook_notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)


class Lead(Base):
    __tablename__ = "leads"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, default=0, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow)

    # Identity
    full_name: Mapped[str] = mapped_column(String(200), default="")
    job_title: Mapped[str] = mapped_column(String(300), default="")
    company_name: Mapped[str] = mapped_column(String(300), default="")
    company_website: Mapped[str] = mapped_column(String(500), default="")
    linkedin_url: Mapped[str] = mapped_column(String(500), default="", index=True)
    location: Mapped[str] = mapped_column(String(200), default="")

    # Contact
    email: Mapped[str] = mapped_column(String(320), default="", index=True)
    phone: Mapped[str] = mapped_column(String(80), default="")
    enrich_status: Mapped[str] = mapped_column(String(20), default="none")  # none|found|not_found|failed
    want_enrich: Mapped[bool] = mapped_column(Boolean, default=False)

    # Source material
    source: Mapped[str] = mapped_column(String(20), default="paste")  # paste|csv|manual
    profile_text: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    # The user's own verdict on the AI's score ("high" = scored too high, "right", "low"), used to calibrate later analyses.
    fit_feedback: Mapped[str] = mapped_column(String(8), default="")
    fit_feedback_note: Mapped[str] = mapped_column(Text, default="")

    # Analysis
    analysis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    analysis_status: Mapped[str] = mapped_column(String(20), default="none")  # none|running|done|failed
    analysis_error: Mapped[str] = mapped_column(Text, default="")

    # Pipeline facts. Stage and next action are derived from these (see services/pipeline.py).
    invite_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    linkedin_message_sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_touch_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    followups_sent: Mapped[int] = mapped_column(Integer, default=0)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    call_booked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lost_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Derived, stored so the queue can be sorted and filtered in SQL.
    stage: Mapped[str] = mapped_column(String(20), default="new", index=True)
    next_action: Mapped[str | None] = mapped_column(String(30), nullable=True)
    next_action_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)

    activities: Mapped[list["Activity"]] = relationship(
        back_populates="lead", cascade="all, delete-orphan", order_by="Activity.id.desc()"
    )
    chat: Mapped[list["ChatMessage"]] = relationship(cascade="all, delete-orphan", order_by="ChatMessage.id")


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    kind: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text, default="")

    lead: Mapped[Lead] = relationship(back_populates="activities")


class ChatMessage(Base):
    """One turn of the reply coach for a lead. Roles: user (kind client_reply or question) and assistant."""

    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(ForeignKey("leads.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    kind: Mapped[str] = mapped_column(String(20), default="")  # client_reply | question | coach
    content: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict | None] = mapped_column(JSON, nullable=True)
