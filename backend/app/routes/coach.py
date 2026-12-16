import re

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Activity, ChatMessage, Lead
from ..schemas import ChatMessageOut, CoachAdvice, CoachIn
from ..services import pipeline, prompts
from ..services.analysis import get_profile
from ..services.llm import LLMError, generate_json
from ..services.website import WebsiteError, read_single_page
from ..services.settings_store import effective

URL_RE = re.compile(r"https?://[^\s<>\")]+", re.I)
SKIP_HOSTS = ("linkedin.com", "wa.me", "whatsapp.com", "calendly.com")


def linked_pages(text: str) -> str:
    """Read up to two pages the prospect linked to, so the coach can use them. Failures are reported, not hidden."""
    out, seen = [], set()
    for raw in URL_RE.findall(text or ""):
        url = raw.rstrip(".,;:!?")
        if url in seen or any(h in url.lower() for h in SKIP_HOSTS):
            continue
        seen.add(url)
        if len(seen) > 2:
            break
        try:
            out.append(read_single_page(url))
        except (WebsiteError, httpx.HTTPError, ValueError) as e:
            out.append(f"[{url}] COULD NOT BE READ: {e}")
    return "\n\n".join(out)


router = APIRouter(prefix="/api/leads/{lead_id}/coach", tags=["coach"])


def _lead(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(404, "Lead not found.")
    return lead


@router.get("", response_model=list[ChatMessageOut])
def history(lead_id: int, db: Session = Depends(get_db)):
    return _lead(db, lead_id).chat


@router.post("", response_model=list[ChatMessageOut])
def ask(lead_id: int, body: CoachIn, db: Session = Depends(get_db)):
    lead = _lead(db, lead_id)
    cfg = effective(db)
    if not cfg.llm_configured:
        raise HTTPException(422, "Add an AI key in Settings to use the reply coach.")
    text = body.message.strip()
    if len(text) < 2:
        raise HTTPException(422, "Write or paste something first.")

    prompt = prompts.coach_user(get_profile(db), lead, lead.chat, text, body.kind, linked_pages(text))
    advice: CoachAdvice | None = None
    last: Exception | None = None
    for _ in range(2):
        try:
            advice = CoachAdvice.model_validate(generate_json(cfg, prompts.COACH_SYSTEM, prompt))
            if advice.reply or advice.answer or advice.read:
                break
        except LLMError as e:
            last = e
            if "key" in str(e).lower():
                break
        except ValueError as e:  # pydantic ValidationError
            last = e
    if advice is None or not (advice.reply or advice.answer or advice.read):
        raise HTTPException(502, str(last) if isinstance(last, LLMError) else "The coach could not answer. Try again.")

    user_msg = ChatMessage(lead_id=lead.id, role="user", kind=body.kind, content=text)
    coach_msg = ChatMessage(
        lead_id=lead.id, role="assistant", kind="coach", content=advice.reply or advice.answer or advice.read, data=advice.model_dump()
    )
    db.add_all([user_msg, coach_msg])

    # A pasted prospect reply means they replied. Record it once so reminders stop.
    if body.kind == "client_reply" and lead.replied_at is None and lead.stage not in pipeline.TERMINAL:
        note = pipeline.apply_action(lead, "replied", cfg)
        db.add(Activity(lead_id=lead.id, kind="replied", note=note))
        pipeline.refresh(lead, cfg)
    db.commit()
    db.refresh(lead)
    return lead.chat


@router.delete("", status_code=204)
def clear(lead_id: int, db: Session = Depends(get_db)):
    lead = _lead(db, lead_id)
    for m in list(lead.chat):
        db.delete(m)
    db.commit()
