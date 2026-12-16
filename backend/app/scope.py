"""Who is asking. Every request that touches user data goes through user_db, which

1. finds the signed-in user (401 if none),
2. stamps the database session with that user's id, and
3. makes every query for leads automatically filter on it, and every new lead carry it.

get_profile() and effective() read the id from the session and refuse to run without one, so a missing
scope fails loudly instead of leaking another account's data.
"""

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request
from sqlalchemy import event
from sqlalchemy.orm import Session, with_loader_criteria

from . import security
from .db import get_db
from .models import Lead, User


@event.listens_for(Session, "do_orm_execute")
def _scope_selects(state) -> None:
    uid = state.session.info.get("uid")
    if uid is not None and state.is_select:
        state.statement = state.statement.options(with_loader_criteria(Lead, Lead.user_id == uid, include_aliases=True))


@event.listens_for(Session, "before_flush")
def _stamp_new_rows(session, flush_context, instances) -> None:
    uid = session.info.get("uid")
    if uid is None:
        return
    for obj in session.new:
        if isinstance(obj, Lead):
            obj.user_id = uid


def uid_of(db: Session) -> int:
    uid = db.info.get("uid")
    if uid is None:
        raise RuntimeError("This database session has no account scope.")
    return uid


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    uid = security.session_user_id(request)
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(401, "Not signed in")
    return user


def user_db(user: User = Depends(current_user), db: Session = Depends(get_db)) -> Iterator[Session]:
    db.info["uid"] = user.id
    yield db
