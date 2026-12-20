"""The notification bell: a plain feed of what happened in this account, built from each lead's activity log.
Nothing new is stored. Only this account's leads are read (the Db is scoped to the signed-in user)."""

from datetime import timezone

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from ..scope import user_db
from ..store import Db
from ..services.serialize import lead_out

router = APIRouter(prefix="/api/notifications", tags=["notifications"])

# kind -> (title, tone). Anything not listed (for example internal profile-read diagnostics) is not shown.
KINDS = {
    "created": ("Lead added", "info"),
    "analyzed": ("Analysis ready", "good"),
    "analysis_failed": ("Analysis failed", "bad"),
    "invite_sent": ("LinkedIn request sent", "info"),
    "email_sent": ("Email sent", "info"),
    "accepted": ("Request accepted", "good"),
    "message_sent": ("LinkedIn message sent", "info"),
    "follow_up_sent": ("Follow-up sent", "info"),
    "replied": ("They replied", "good"),
    "lost": ("Closed as lost", "neutral"),
    "enriched": ("Contact details found", "info"),
    "profile_fetch_failed": ("Could not read the LinkedIn profile", "bad"),
}


class NotificationOut(BaseModel):
    id: int
    at: str
    kind: str
    tone: str
    title: str
    text: str
    lead_id: int
    lead_name: str


@router.get("", response_model=list[NotificationOut])
def notifications(limit: int = Query(40, ge=1, le=100), db: Db = Depends(user_db)):
    out: list[NotificationOut] = []
    for lead in db.find_leads({}, sort=[("updated_at", -1)], limit=150):
        name = lead_out(lead).full_name or lead.linkedin_url or lead.email or "A lead"
        for act in lead.activities[:12]:
            meta = KINDS.get(act.kind)
            if not meta or not act.created_at:
                continue
            at = act.created_at if act.created_at.tzinfo else act.created_at.replace(tzinfo=timezone.utc)
            out.append(NotificationOut(id=act.id, at=at.isoformat(), kind=act.kind, tone=meta[1], title=meta[0], text=act.note or "", lead_id=lead.id, lead_name=name))
    out.sort(key=lambda n: n.at, reverse=True)
    return out[:limit]
