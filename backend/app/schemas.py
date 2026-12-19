from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator


def _iso(d: datetime | None) -> str | None:
    return d.isoformat() + "Z" if d else None


# All timestamps are stored as naive UTC and sent to the browser as ISO strings with a Z suffix.
UTC = Annotated[datetime | None, PlainSerializer(_iso, return_type=str | None)]


# ---------- Business profile ----------


class ICP(BaseModel):
    industries: list[str] = []
    roles: list[str] = []
    company_size: str = ""
    regions: list[str] = []
    pains: list[str] = []
    disqualifiers: list[str] = []


class ProfileIn(BaseModel):
    business_name: str = ""
    website_url: str = ""
    sender_name: str = ""
    what_we_do: str = ""
    services: list[str] = []
    offer_notes: str = ""
    tone: str = "Direct, warm, short. No hype."
    icp: ICP = ICP()
    onboarded: bool = False
    outreach_template: str = ""
    sender_title: str = ""
    whatsapp: str = ""
    booking_url: str = ""
    video_url: str = ""
    postal_address: str = ""
    pricing_notes: str = ""
    playbook_notes: str = ""


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)
    updated_at: UTC = None


class ProfileAnalyzeIn(BaseModel):
    website_url: str = ""
    linkedin_url: str = ""
    description: str = ""  # anything the founder pasted: LinkedIn About, a short bio


class SuggestIn(BaseModel):
    field: Literal["services", "industries", "roles", "regions", "pains", "disqualifiers"]
    query: str = Field(min_length=2, max_length=60)
    have: list[str] = Field(default=[], max_length=80)


class SuggestOut(BaseModel):
    items: list[str] = []
    ai: bool = False  # false when no AI is available to this account for typing suggestions


class Suggestions(BaseModel):
    services: list[str] = []
    industries: list[str] = []
    roles: list[str] = []
    regions: list[str] = []
    pains: list[str] = []
    disqualifiers: list[str] = []


class ProfileAnalyzeOut(BaseModel):
    profile: ProfileIn
    demo: bool = False
    notes: list[str] = []
    read: list[str] = []  # which sources were actually read, e.g. "Your website", "LinkedIn profile"
    suggestions: Suggestions = Suggestions()


# ---------- AI analysis (also the JSON contract with the model) ----------


class Extracted(BaseModel):
    full_name: str = ""
    job_title: str = ""
    company_name: str = ""
    company_website: str = ""
    location: str = ""


class Evidence(BaseModel):
    claim: str
    source: Literal["profile", "website", "apollo", "your_profile", "inferred"] = "inferred"

    @field_validator("source", mode="before")
    @classmethod
    def _coerce_source(cls, v):
        allowed = {"profile", "website", "apollo", "your_profile", "inferred"}
        return v if v in allowed else "inferred"


class Message(BaseModel):
    subject: str = ""
    body: str = ""


class FollowUp(BaseModel):
    angle: str = ""
    body: str = ""


class Criterion(BaseModel):
    """One graded line of the fit scorecard. The model grades; the app computes the score from the grades."""

    key: str = ""
    label: str = ""
    level: Literal["strong", "partial", "weak", "unknown"] = "unknown"
    note: str = ""
    weight: int = 0

    @field_validator("level", mode="before")
    @classmethod
    def _coerce_level(cls, v):
        v = str(v or "").strip().lower()
        return v if v in ("strong", "partial", "weak", "unknown") else "unknown"

    @field_validator("key", mode="before")
    @classmethod
    def _norm_key(cls, v):
        return str(v or "").strip().lower()

    @field_validator("note", "label", mode="before")
    @classmethod
    def _text(cls, v):
        return "" if v is None else str(v).strip()


class Analysis(BaseModel):
    extracted: Extracted = Extracted()
    summary: str = ""
    fit_score: int = 0
    fit_label: Literal["strong", "possible", "weak"] = "possible"
    scorecard: list[Criterion] = []
    disqualifier_hit: str = ""
    disqualifier_evidence: str = ""  # their own words showing the poor-fit sign; a hit without it is dropped
    prospect_type: Literal["buyer", "peer", ""] = ""
    peer_evidence: str = ""  # their own words showing they sell similar services; a peer verdict without it is dropped
    confidence: Literal["high", "medium", "low", ""] = ""
    score_notes: list[str] = []
    why_fit: str = ""
    pros: list[str] = []
    cons: list[str] = []
    pains: list[str] = []
    approach: str = ""
    offer: str = ""
    linkedin_invite_note: str = ""
    first_message: Message = Message()
    linkedin_message: str = ""
    follow_ups: list[FollowUp] = []
    evidence: list[Evidence] = []
    data_gaps: list[str] = []
    demo: bool = False

    @field_validator("prospect_type", mode="before")
    @classmethod
    def _ptype(cls, v):
        v = str(v or "").strip().lower()
        return v if v in ("buyer", "peer") else ""

    @field_validator("fit_score", mode="before")
    @classmethod
    def _clamp_score(cls, v):
        try:
            return max(0, min(100, int(round(float(v)))))
        except (TypeError, ValueError):
            return 0

    @field_validator("fit_label", mode="before")
    @classmethod
    def _coerce_label(cls, v):
        return v if v in ("strong", "possible", "weak") else "possible"

    @field_validator("linkedin_invite_note", mode="after")
    @classmethod
    def _trim_note(cls, v: str) -> str:
        v = (v or "").strip()
        if len(v) <= 300:
            return v
        cut = v[:300].rsplit(" ", 1)[0].rstrip(",;:- ")
        return cut + "."


# ---------- Leads ----------


class LeadCreate(BaseModel):
    profile_text: str = ""
    linkedin_url: str = ""
    company_website: str = ""
    full_name: str = ""
    job_title: str = ""
    company_name: str = ""
    email: str = ""
    notes: str = ""
    enrich: bool = False


class LeadPatch(BaseModel):
    full_name: str | None = None
    job_title: str | None = None
    company_name: str | None = None
    company_website: str | None = None
    linkedin_url: str | None = None
    location: str | None = None
    email: str | None = None
    phone: str | None = None
    notes: str | None = None
    analysis: Analysis | None = None


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: UTC = None
    kind: str
    note: str = ""


class ActionButton(BaseModel):
    action: str
    label: str
    tone: Literal["primary", "default", "danger"] = "default"
    days: int | None = None


class Draft(BaseModel):
    key: str
    title: str
    subject: str = ""
    body: str = ""
    note: str = ""


class FullPosition(BaseModel):
    title: str = ""
    company: str = ""
    company_url: str = ""
    location: str = ""
    start: str = ""
    end: str = ""
    duration: str = ""
    description: str = ""
    insights: str = ""


class FullEducation(BaseModel):
    school: str = ""
    school_url: str = ""
    degree: str = ""
    field: str = ""
    start: str = ""
    end: str = ""


class FullSkill(BaseModel):
    name: str = ""
    endorsements: int | None = None


class FullCertification(BaseModel):
    name: str = ""
    issuer: str = ""
    authority: str = ""
    start: str = ""
    end: str = ""


class FullCompany(BaseModel):
    name: str = ""
    url: str = ""
    public_id: str = ""


class FullSection(BaseModel):
    key: str = ""
    label: str = ""
    items: list[str] = []


class FullProfile(BaseModel):
    """Every section of the Actor's row for display: no limits, original line breaks, nothing deduplicated. No picture links,
    logos, ids, birth date or pronoun."""

    headline: str = ""
    about: str = ""
    location: str = ""
    country_code: str = ""
    followers: str = ""
    connections: str = ""
    verified: bool | None = None
    premium: bool | None = None
    creator: bool | None = None
    influencer: bool | None = None
    profile_created: str = ""
    current_company: FullCompany = FullCompany()
    positions: list[FullPosition] = []
    educations: list[FullEducation] = []
    skills: list[FullSkill] = []
    certifications: list[FullCertification] = []
    other: list[FullSection] = []


class LinkedInData(BaseModel):
    """The LinkedIn details saved when a profile was read automatically. Only the mapped fields: never the raw Actor output
    and never the picture link. Values pass through as saved; nothing is added."""

    headline: str = ""
    about: str = ""
    location: str = ""
    country: str = ""
    followers: str = ""
    connections: str = ""
    experience: list[str] = []
    education: list[str] = []
    skills: list[str] = []
    certifications: list[str] = []
    languages: list[str] = []
    honors: list[str] = []
    volunteering: list[str] = []
    organizations: list[str] = []
    projects: list[str] = []
    full: FullProfile | None = None  # complete sections; the lists above are the older, shorter version

    @field_validator("full", mode="before")
    @classmethod
    def _full(cls, v):
        return v if isinstance(v, dict) else None

    @field_validator("headline", "about", "location", "country", "followers", "connections", mode="before")
    @classmethod
    def _text(cls, v):
        return "" if v is None else str(v)

    @field_validator("experience", "education", "skills", "certifications", "languages", "honors", "volunteering", "organizations", "projects", mode="before")
    @classmethod
    def _items(cls, v):
        return [str(x) for x in v if x not in (None, "")] if isinstance(v, list) else []


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: UTC = None
    updated_at: UTC = None
    full_name: str = ""
    job_title: str = ""
    company_name: str = ""
    employment: str = ""
    company_website: str = ""
    linkedin_url: str = ""
    location: str = ""
    email: str = ""
    phone: str = ""
    enrich_status: str = "none"
    source: str = "paste"
    notes: str = ""
    analysis: Analysis | None = None
    analysis_status: str = "none"
    analysis_error: str = ""
    fit_feedback: str = ""
    fit_feedback_note: str = ""
    stage: str = "new"
    next_action: str | None = None
    next_action_label: str = ""
    next_action_at: UTC = None
    followups_sent: int = 0
    invite_sent_at: UTC = None
    accepted_at: UTC = None
    email_sent_at: UTC = None
    linkedin_message_sent_at: UTC = None
    contact_path: Literal["email_and_linkedin", "linkedin_only"] = "linkedin_only"
    buttons: list[ActionButton] = []
    more_actions: list[ActionButton] = []
    drafts: list[Draft] = []


class LeadDetail(LeadOut):
    profile_text: str = ""
    profile_data: LinkedInData | None = None  # only for leads whose LinkedIn profile was read automatically
    activities: list[ActivityOut] = []


class ActionIn(BaseModel):
    action: Literal[
        "invite_sent",
        "undo_invite",
        "accepted",
        "email_sent",
        "message_sent",
        "follow_up_sent",
        "replied",
        "call_booked",
        "lost",
        "snooze",
        "reopen",
    ]
    days: int | None = Field(default=None, ge=1, le=60)


class FitFeedbackIn(BaseModel):
    verdict: Literal["high", "right", "low", ""]
    note: str = Field(default="", max_length=600)


class ConnectionsResult(BaseModel):
    marked_accepted: int
    already_connected: int
    in_file: int


class ImportResult(BaseModel):
    created: int
    skipped_duplicates: int
    skipped_empty: int
    errors: list[str] = []


class QueueOut(BaseModel):
    overdue: list[LeadOut] = []
    today: list[LeadOut] = []
    upcoming: list[LeadOut] = []
    counts: dict[str, int] = {}


# ---------- Settings ----------


class SettingsOut(BaseModel):
    llm_provider: str = ""
    llm_model: str = ""
    llm_configured: bool = False
    llm_key_hint: str = ""
    apollo_configured: bool = False
    apollo_key_hint: str = ""
    followup_gaps: list[int] = [3, 5, 7]
    invite_check_days: int = 7
    closeout_days: int = 7
    auth_required: bool = True
    demo_mode: bool = True
    uses_server_key: bool = False
    # Today's use of what the server pays for. A limit of None means no limit (the owner, or the account's own AI key).
    linkedin_reads_used: int = 0
    linkedin_reads_limit: int | None = None
    ai_actions_used: int = 0
    ai_actions_limit: int | None = None


class SettingsIn(BaseModel):
    llm_provider: Literal["openai", "anthropic", ""] | None = None
    llm_model: str | None = None
    llm_api_key: str | None = None
    clear_llm_key: bool = False
    apollo_api_key: str | None = None
    clear_apollo_key: bool = False
    followup_gaps: list[int] | None = None
    invite_check_days: int | None = Field(default=None, ge=1, le=60)
    closeout_days: int | None = Field(default=None, ge=1, le=60)

    @field_validator("followup_gaps")
    @classmethod
    def _gaps(cls, v):
        if v is None:
            return v
        if not 1 <= len(v) <= 6 or any(d < 1 or d > 60 for d in v):
            raise ValueError("Use 1 to 6 follow-up gaps, each between 1 and 60 days")
        return v


class LoginIn(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)


class SignupIn(BaseModel):
    name: str = Field(default="", max_length=200)
    email: str = Field(max_length=320)
    password: str = Field(min_length=8, max_length=200)


class PasswordIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(min_length=8, max_length=200)


class DeleteAccountIn(BaseModel):
    password: str = Field(max_length=200)


class UserOut(BaseModel):
    id: int
    email: str
    name: str = ""
    is_admin: bool = False


# ---------- Reply coach ----------


class CoachIn(BaseModel):
    message: str = Field(min_length=2, max_length=8000)
    kind: Literal["client_reply", "question"] = "client_reply"


class CoachAdvice(BaseModel):
    """What the model returns for one coach turn. Every field is optional so a partial answer still renders."""

    read: str = ""
    answer: str = ""
    reply: str = ""
    ask_them: list[str] = []
    pricing: str = ""
    next_step: str = ""
    watch_out: list[str] = []

    @field_validator("ask_them", "watch_out", mode="before")
    @classmethod
    def _as_list(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [v] if v.strip() else []
        return [str(x) for x in v if str(x).strip()][:6]

    @field_validator("read", "answer", "reply", "pricing", "next_step", mode="before")
    @classmethod
    def _as_text(cls, v):
        return "" if v is None else str(v).strip()


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: UTC = None
    role: str
    kind: str
    content: str
    data: dict | None = None
