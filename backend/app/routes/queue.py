from datetime import timedelta

from fastapi import APIRouter, Depends, Query
from ..scope import user_db
from ..models import utcnow
from ..store import Db
from ..schemas import QueueOut
from ..services.serialize import lead_out

router = APIRouter(prefix="/api/queue", tags=["queue"])


@router.get("", response_model=QueueOut)
def queue(tz: int = Query(0, description="Minutes east of UTC, e.g. 300 for Pakistan"), db: Db = Depends(user_db)):
    """What to do today, grouped by urgency. 'Today' is the user's local day, not the server's."""
    offset = timedelta(minutes=max(-840, min(840, tz)))
    now = utcnow()
    local_midnight = (now + offset).replace(hour=0, minute=0, second=0, microsecond=0)
    start = local_midnight - offset
    end = start + timedelta(days=1)
    horizon = end + timedelta(days=7)

    leads = db.find_leads(
        {"next_action": {"$ne": None}, "next_action_at": {"$ne": None, "$lt": horizon}},
        sort=[("next_action_at", 1), ("_id", 1)],
    )
    overdue, today, upcoming = [], [], []
    for lead in leads:
        due = lead.next_action_at
        if due < start and lead.next_action != "start_outreach":
            overdue.append(lead_out(lead))
        elif due < end:
            today.append(lead_out(lead))
        else:
            upcoming.append(lead_out(lead))
    return QueueOut(
        overdue=overdue,
        today=today,
        upcoming=upcoming,
        counts={"overdue": len(overdue), "today": len(today), "upcoming": len(upcoming), "due": len(overdue) + len(today)},
    )
