"""The outreach pipeline.

A lead's stage, next action and due date are not edited by hand. They are derived from a small set
of facts (invite sent, accepted, email sent, ...) so the state can never contradict itself.

Flow (matches the product's user flow):
  email found      -> send email AND LinkedIn request -> follow-ups
  no email         -> LinkedIn request -> wait -> accepted -> LinkedIn message -> follow-ups
"""

import re
from datetime import datetime, timedelta

from ..models import Lead, utcnow
from ..schemas import ActionButton, Draft
from .settings_store import EffectiveConfig

TERMINAL = ("lost", "replied", "call_booked")

NEXT_ACTION_LABELS = {
    "start_outreach": "Start outreach",
    "check_acceptance": "Check if they accepted",
    "send_message": "Send LinkedIn message",
    "follow_up": "Send follow-up",
    "close_out": "Close out or wait",
}


def _naive(dt: datetime) -> datetime:
    return dt.replace(tzinfo=None) if dt.tzinfo else dt


def contact_path(lead: Lead) -> str:
    return "email_and_linkedin" if lead.email else "linkedin_only"


def derive(lead: Lead, cfg: EffectiveConfig) -> tuple[str, str | None, datetime | None]:
    """Return (stage, next_action, next_action_at) from the lead's recorded facts."""
    if lead.lost_at:
        return "lost", None, None
    if lead.call_booked_at:
        return "call_booked", None, None
    if lead.replied_at:
        return "replied", None, None

    analyzed = lead.analysis_status == "done" and bool(lead.analysis)
    contacted = bool(lead.email_sent_at or lead.linkedin_message_sent_at)

    if contacted:
        stage = "contacted"
    elif lead.accepted_at:
        stage = "connected"
    elif lead.invite_sent_at:
        stage = "invite_sent"
    elif analyzed:
        stage = "ready"
    else:
        stage = "new"

    action: str | None = None
    due: datetime | None = None

    if lead.accepted_at and not lead.linkedin_message_sent_at:
        action, due = "send_message", lead.accepted_at
    elif contacted:
        base = lead.last_touch_at or lead.email_sent_at or lead.linkedin_message_sent_at
        gaps = cfg.followup_gaps
        if lead.followups_sent < len(gaps):
            action, due = "follow_up", base + timedelta(days=gaps[lead.followups_sent])
        else:
            action, due = "close_out", base + timedelta(days=cfg.closeout_days)
    elif lead.invite_sent_at:
        action, due = "check_acceptance", lead.invite_sent_at + timedelta(days=cfg.invite_check_days)
    elif analyzed:
        action, due = "start_outreach", lead.created_at

    if action and lead.snoozed_until and (due is None or lead.snoozed_until > due):
        due = lead.snoozed_until
    return stage, action, due


def refresh(lead: Lead, cfg: EffectiveConfig) -> None:
    lead.stage, lead.next_action, lead.next_action_at = derive(lead, cfg)


def apply_action(lead: Lead, action: str, cfg: EffectiveConfig, days: int | None = None) -> str:
    """Record an outreach event. Returns the activity note. Raises ValueError for invalid moves."""
    now = utcnow()
    closed = lead.stage in TERMINAL
    if closed and action != "reopen":
        raise ValueError("This lead is closed. Reopen it first.")

    if action == "invite_sent":
        if lead.invite_sent_at:
            raise ValueError("The LinkedIn request is already marked as sent.")
        lead.invite_sent_at = now
        note = "LinkedIn request sent"
    elif action == "accepted":
        if lead.accepted_at:
            raise ValueError("Already marked as accepted.")
        lead.accepted_at = now
        lead.invite_sent_at = lead.invite_sent_at or now
        note = "Accepted the LinkedIn request"
    elif action == "undo_invite":
        if not lead.invite_sent_at:
            raise ValueError("The LinkedIn request is not marked as sent.")
        if lead.accepted_at or lead.linkedin_message_sent_at:
            raise ValueError("Too late to undo: they already accepted or you already messaged them.")
        lead.invite_sent_at = None
        note = "Request sent was undone"
    elif action == "email_sent":
        lead.email_sent_at = lead.email_sent_at or now
        lead.last_touch_at = now
        note = "Email sent"
    elif action == "message_sent":
        lead.linkedin_message_sent_at = lead.linkedin_message_sent_at or now
        lead.last_touch_at = now
        note = "LinkedIn message sent"
    elif action == "follow_up_sent":
        if not (lead.email_sent_at or lead.linkedin_message_sent_at):
            raise ValueError("Send the first message before following up.")
        lead.followups_sent += 1
        lead.last_touch_at = now
        note = f"Follow-up {lead.followups_sent} sent"
    elif action == "replied":
        lead.replied_at = now
        note = "They replied"
    elif action == "call_booked":
        lead.call_booked_at = now
        lead.replied_at = lead.replied_at or now
        note = "Call booked"
    elif action == "lost":
        lead.lost_at = now
        note = "Marked as lost"
    elif action == "snooze":
        d = days or 2
        lead.snoozed_until = now + timedelta(days=d)
        note = f"Snoozed for {d} days"
    elif action == "reopen":
        lead.lost_at = lead.replied_at = lead.call_booked_at = None
        note = "Reopened"
    else:
        raise ValueError(f"Unknown action: {action}")

    if action not in ("snooze",):
        lead.snoozed_until = None
    refresh(lead, cfg)
    return note


def buttons_for(lead: Lead) -> list[ActionButton]:
    """The one to three things the user can do next, primary first."""
    a = lead.next_action
    if a == "start_outreach":
        if lead.email:
            out = [ActionButton(action="email_sent", label="Email sent", tone="primary")]
            out.append(ActionButton(action="invite_sent", label="LinkedIn request sent"))
            return out
        return [ActionButton(action="invite_sent", label="Request sent", tone="primary")]
    if a == "check_acceptance":
        return [
            ActionButton(action="accepted", label="They accepted", tone="primary"),
            ActionButton(action="snooze", label="Not yet, check in 3 days", days=3),
            ActionButton(action="lost", label="Give up", tone="danger"),
        ]
    if a == "send_message":
        return [
            ActionButton(action="message_sent", label="Message sent", tone="primary"),
            ActionButton(action="snooze", label="Snooze 2 days", days=2),
        ]
    if a == "follow_up":
        return [
            ActionButton(action="follow_up_sent", label="Follow-up sent", tone="primary"),
            ActionButton(action="replied", label="They replied"),
            ActionButton(action="snooze", label="Snooze 2 days", days=2),
        ]
    if a == "close_out":
        return [
            ActionButton(action="lost", label="Mark as lost", tone="primary"),
            ActionButton(action="replied", label="They replied"),
            ActionButton(action="snooze", label="Wait a week", days=7),
        ]
    if lead.stage in TERMINAL:
        return [ActionButton(action="reopen", label="Reopen", tone="primary")]
    return []


def more_actions_for(lead: Lead) -> list[ActionButton]:
    """Everything else that can happen to an open lead, shown in a quiet menu."""
    if lead.stage in TERMINAL:
        return []
    out: list[ActionButton] = []
    shown = {b.action for b in buttons_for(lead)}
    if not lead.invite_sent_at:
        out.append(ActionButton(action="invite_sent", label="LinkedIn request sent"))
    elif not lead.accepted_at:
        out.append(ActionButton(action="accepted", label="They accepted"))
    if not lead.email_sent_at and lead.email:
        out.append(ActionButton(action="email_sent", label="Email sent"))
    out += [
        ActionButton(action="replied", label="They replied"),
        ActionButton(action="call_booked", label="Call booked"),
        ActionButton(action="lost", label="Mark as lost", tone="danger"),
    ]
    return [b for b in out if b.action not in shown]


# Older saved messages may say "I reached out via email" when no email exists. This only warns; it never edits the text.
EARLIER_EMAIL_RE = re.compile(r"\b(reached out|wrote to you|emailed you|sent you an email|my (?:previous|last|earlier) (?:email|message))\b|\bvia email\b", re.I)


def drafts_for(lead: Lead) -> list[Draft]:
    """The text to send for the current next action."""
    a = (lead.analysis or {}) if lead.analysis_status == "done" else {}
    if not a:
        return []
    first = a.get("first_message") or {}
    if lead.next_action == "start_outreach":
        out: list[Draft] = []
        if lead.email:
            out.append(Draft(key="email", title="Email", subject=first.get("subject", ""), body=first.get("body", "")))
        note = a.get("linkedin_invite_note", "")
        if note:
            out.append(Draft(key="invite", title="LinkedIn request note", body=note))
        return out
    if lead.next_action == "send_message":
        note = ""
        if lead.accepted_at and (utcnow() - _naive(lead.accepted_at)).total_seconds() < 3 * 3600:
            note = "They accepted a moment ago. Wait a few hours, or until tomorrow, before sending this. Two messages minutes apart look automated."
        body = a.get("linkedin_message") or first.get("body", "")
        if not lead.email_sent_at and EARLIER_EMAIL_RE.search(body):
            note = (note + " " if note else "") + "This text mentions an earlier email, but you have not emailed them. Edit that part, or run the analysis again, before sending."
        return [Draft(key="message", title="LinkedIn message", body=body, note=note)]
    if lead.next_action == "follow_up":
        fus = a.get("follow_ups") or []
        i = lead.followups_sent
        if i < len(fus):
            f = fus[i]
            return [Draft(key=f"follow_up_{i + 1}", title=f"Follow-up {i + 1}", subject=first.get("subject", ""), body=f.get("body", ""))]
    return []


def action_label(lead: Lead) -> str:
    a = lead.next_action
    if not a:
        return ""
    if a == "start_outreach":
        return "Send email and LinkedIn request" if lead.email else "Send LinkedIn request"
    if a == "follow_up":
        return f"Send follow-up {lead.followups_sent + 1}"
    return NEXT_ACTION_LABELS[a]
