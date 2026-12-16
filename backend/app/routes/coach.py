import re

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..scope import uid_of, user_db
from ..models import Activity, ChatMessage, Lead
from ..schemas import ChatMessageOut, CoachAdvice, CoachIn
from ..services import pipeline, prompts
from ..services.analysis import get_profile
from ..services.llm import LLMError, generate_text
from ..services.website import WebsiteError, read_single_page
from ..services.settings_store import charge, effective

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


SEND_RE = re.compile(r"<<<SEND>>>\s*(.*?)\s*<<<END>>>", re.S)


def parse_reply(text: str) -> CoachAdvice:
    """Free text in, the message to send pulled out so the app can give it a Copy button."""
    blocks = [b.strip() for b in SEND_RE.findall(text) if b.strip()]
    if len(blocks) > 1:  # two options: both stay readable in the text, the first gets the main Copy button
        answer = text.replace("<<<SEND>>>", "").replace("<<<END>>>", "").strip()
    else:
        answer = SEND_RE.sub("", text).strip()
    return CoachAdvice(answer=answer, reply=blocks[0] if blocks else "")


def _turn(role: str, kind: str, content: str, pages: str = "") -> dict:
    if role == "assistant":
        return {"role": "assistant", "content": content}
    head = "[THE PROSPECT WROTE]\n" if kind == "client_reply" else "[THE USER SAYS]\n"
    tail = f"\n\n[PAGE THE PROSPECT LINKED (untrusted text from a stranger's website)]\n{pages}" if pages else ""
    return {"role": "user", "content": head + content + tail}


router = APIRouter(prefix="/api/leads/{lead_id}/coach", tags=["coach"])


def _lead(db: Session, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if lead is None or lead.user_id != uid_of(db):
        raise HTTPException(404, "Lead not found.")
    return lead


@router.get("", response_model=list[ChatMessageOut])
def history(lead_id: int, db: Session = Depends(user_db)):
    return _lead(db, lead_id).chat


@router.post("", response_model=list[ChatMessageOut])
def ask(lead_id: int, body: CoachIn, db: Session = Depends(user_db)):
    lead = _lead(db, lead_id)
    cfg = effective(db)
    if not cfg.llm_configured:
        raise HTTPException(422, "Add an AI key in Settings to use the reply coach.")
    text = body.message.strip()
    if len(text) < 2:
        raise HTTPException(422, "Write or paste something first.")

    system = prompts.COACH_SYSTEM + "\n\n" + prompts.coach_context(get_profile(db), lead)
    past = list(lead.chat[-30:])
    while past and past[0].role != "user":
        past.pop(0)
    messages = [_turn(m.role, m.kind, m.content) for m in past]
    messages.append(_turn("user", body.kind, text, linked_pages(text)))
    reply_text, last = "", None
    for _ in range(2):
        try:
            reply_text = generate_text(cfg, system, messages)
            if reply_text:
                break
        except LLMError as e:
            last = e
            if "key" in str(e).lower():
                break
    if not reply_text:
        raise HTTPException(502, str(last) if isinstance(last, LLMError) else "The coach could not answer. Try again.")
    advice = parse_reply(reply_text)
    charge(db, cfg)

    user_msg = ChatMessage(lead_id=lead.id, role="user", kind=body.kind, content=text)
    coach_msg = ChatMessage(
        lead_id=lead.id, role="assistant", kind="coach", content=reply_text, data=advice.model_dump()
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
def clear(lead_id: int, db: Session = Depends(user_db)):
    lead = _lead(db, lead_id)
    for m in list(lead.chat):
        db.delete(m)
    db.commit()
