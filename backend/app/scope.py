"""Who is asking. Every request that touches account data goes through user_db, which finds the signed-in
account (401 if none) and hands back a database handle locked to that account's id. See store.py for how the
lock works: the handle itself refuses to run a query without it."""

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request

from . import security
from .models import User
from .store import Db, get_database


def get_db() -> Iterator[Db]:
    yield Db(get_database())


def uid_of(db: Db) -> int:
    return db.require_uid()


def current_user(request: Request, db: Db = Depends(get_db)) -> User:
    user = db.get_user(security.session_user_id(request))
    if user is None:
        raise HTTPException(401, "Not signed in")
    return user


def user_db(user: User = Depends(current_user), db: Db = Depends(get_db)) -> Iterator[Db]:
    db.uid = user.id
    yield db
