import re

import httpx
from fastapi import APIRouter, Depends, HTTPException

from ..scope import user_db
from ..models import Lead
from ..store import Db
from ..schemas import ChatMessageOut, CoachAdvice, CoachIn
from ..services import pipeline, prompts
from ..services.analysis import get_profile
from ..services.llm import LimitReached, LLMError, generate_text, reserve_ai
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


def _lead(db: Db, lead_id: int) -> Lead:
    lead = db.get_lead(lead_id)
    if lead is None:
        raise HTTPException(404, "Lead not found.")
    return lead


@router.get("", response_model=list[ChatMessageOut])
def history(lead_id: int, db: Db = Depends(user_db)):
    return _lead(db, lead_id).chat


@router.post("", response_model=list[ChatMessageOut])
def ask(lead_id: int, body: CoachIn, db: Db = Depends(user_db)):
    lead = _lead(db, lead_id)
    cfg = effective(db)
    if not cfg.llm_configured:
        raise HTTPException(422, "The reply coach is not available: no AI key is set up on this server.")
    text = body.message.strip()
    if len(text) < 2:
        raise HTTPException(422, "Write or paste something first.")

    system = prompts.COACH_SYSTEM + "\n\n" + prompts.coach_context(get_profile(db), lead)
    past = list(lead.chat[-30:])
    while past and past[0].role != "user":
        past.pop(0)
    messages = [_turn(m.role, m.kind, m.content) for m in past]
    messages.append(_turn("user", body.kind, text, linked_pages(text)))
    try:
        reserve_ai(db, cfg)
    except LimitReached as e:
        raise HTTPException(429, str(e)) from e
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

    db.add_chat(lead, "user", body.kind, text)
    db.add_chat(lead, "assistant", "coach", reply_text, advice.model_dump())

    # A pasted prospect reply means they replied. Record it once so reminders stop. Not before anything was sent:
    # then the text is almost certainly the user talking to the coach, and marking "replied" would hide the lead's real next step.
    contacted = bool(lead.email_sent_at or lead.linkedin_message_sent_at)
    if body.kind == "client_reply" and contacted and lead.replied_at is None and lead.stage not in pipeline.TERMINAL:
        note = pipeline.apply_action(lead, "replied", cfg)
        db.log(lead, "replied", note)
        pipeline.refresh(lead, cfg)
    db.commit()
    db.refresh(lead)
    return lead.chat


@router.delete("", status_code=204)
def clear(lead_id: int, db: Db = Depends(user_db)):
    lead = _lead(db, lead_id)
    db.clear_chat(lead)
    db.commit()
