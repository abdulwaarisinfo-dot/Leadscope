"""Mark leads as accepted from the person's own LinkedIn "Connections" export (a CSV they download from LinkedIn).

LinkedIn's file starts with a few lines of notes, then a header row (First Name, Last Name, URL, Email Address, Company, Position,
Connected On) and one row per connection. Only the profile link and the date are used; nothing else is read or stored.
Matching is by profile link, per account. Nothing here needs a LinkedIn login or cookies.
"""

import csv
import io
import re
from datetime import datetime, timezone
from urllib.parse import unquote

from ..models import Lead
from ..store import Db
from . import pipeline
from .settings_store import EffectiveConfig

_SLUG = re.compile(r"linkedin\.com/in/([^/?#\s]+)", re.I)
_DATE_FORMATS = ("%d %b %Y", "%b %d, %Y", "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y")


def _slug(url: str) -> str:
    m = _SLUG.search(url or "")
    return unquote(m.group(1)).strip().lower() if m else ""


def _when(text: str) -> datetime | None:
    text = (text or "").strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def read_connections(text: str) -> list[tuple[str, datetime | None]]:
    """(profile slug, connected-on date) for every row. Raises ValueError when no header with a URL column is found."""
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    head = next((i for i, r in enumerate(rows) if any(c.strip().lower() == "url" for c in r)), None)
    if head is None:
        raise ValueError("That does not look like LinkedIn's Connections file. It should have a URL column.")
    cols = [c.strip().lower() for c in rows[head]]
    u = cols.index("url")
    d = cols.index("connected on") if "connected on" in cols else None
    out = []
    for r in rows[head + 1:]:
        if len(r) <= u:
            continue
        slug = _slug(r[u])
        if slug:
            out.append((slug, _when(r[d]) if d is not None and len(r) > d else None))
    return out


def apply_connections(db: Db, cfg: EffectiveConfig, text: str) -> dict:
    """Mark every lead of this account whose request is waiting and who appears in the file as accepted. Returns counts."""
    found = {slug: when for slug, when in read_connections(text)}
    marked = already = 0
    for lead in db.find_leads({"linkedin_url": {"$nin": ["", None]}}):
        slug = _slug(lead.linkedin_url)
        if not slug or slug not in found:
            continue
        if lead.accepted_at or not lead.invite_sent_at:
            already += 1  # connected, but nothing waiting: left exactly as it is
            continue
        try:
            note = pipeline.apply_action(lead, "accepted", cfg)
        except ValueError:
            continue  # a closed lead stays closed
        when = found[slug]
        if when is not None:
            when = min(when, datetime.now(timezone.utc).replace(tzinfo=None)).replace(tzinfo=timezone.utc)  # never a day in the future
            if lead.invite_sent_at and when.replace(tzinfo=None) > lead.invite_sent_at.replace(tzinfo=None):
                lead.accepted_at = when  # the real day, never earlier than the day the request was marked sent
                pipeline.refresh(lead, cfg)
        db.log(lead, "accepted", note + " (found in your Connections file)")
        marked += 1
    db.commit()
    return {"marked_accepted": marked, "already_connected": already, "in_file": len(found)}
