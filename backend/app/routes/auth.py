from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import security
from ..config import get_settings
from ..db import get_db
from ..models import KV, BusinessProfile, Lead, User
from ..schemas import DeleteAccountIn, LoginIn, PasswordIn, SignupIn, UserOut
from ..scope import current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

LEGACY_KEYS = ("openai_api_key", "anthropic_api_key", "llm_provider", "llm_model", "apollo_api_key", "followup_gaps", "invite_check_days", "closeout_days")


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _user_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User)) or 0


def _has_legacy_data(db: Session) -> bool:
    """Data from before accounts existed (single-user days) that the first signup should inherit."""
    leads = db.scalar(select(func.count()).select_from(Lead).where(Lead.user_id == 0)) or 0
    profile = db.scalar(select(func.count()).select_from(BusinessProfile).where(BusinessProfile.user_id == 0)) or 0
    return bool(leads or profile)


def _adopt_legacy(db: Session, user: User) -> None:
    db.execute(update(Lead).where(Lead.user_id == 0).values(user_id=user.id))
    db.execute(update(BusinessProfile).where(BusinessProfile.user_id == 0).values(user_id=user.id))
    for key in LEGACY_KEYS:
        row = db.get(KV, key)
        if row is not None and db.get(KV, f"u{user.id}:{key}") is None:
            db.add(KV(key=f"u{user.id}:{key}", value=row.value, secret=row.secret))
            db.delete(row)


@router.get("/status")
def status(request: Request, db: Session = Depends(get_db)):
    uid = security.session_user_id(request)
    user = db.get(User, uid) if uid else None
    first = _user_count(db) == 0
    return {
        "authenticated": user is not None,
        "user": UserOut.model_validate(user, from_attributes=True) if user else None,
        "first_user": first,
        "signup_open": get_settings().signup_open or first,
        # Only the very first account on a server that already holds data needs the old APP_PASSWORD as a setup code.
        "needs_setup_code": first and bool(get_settings().app_password) and _has_legacy_data(db),
    }


@router.post("/signup")
def signup(body: SignupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    security.throttle(f"signup:{_ip(request)}", limit=10, window=3600)
    email = security.normalize_email(body.email)
    if not security.valid_email(email):
        raise HTTPException(422, "That does not look like an email address.")
    first = _user_count(db) == 0
    if not first and not get_settings().signup_open:
        raise HTTPException(403, "Sign-ups are closed.")
    legacy = first and _has_legacy_data(db)
    if legacy and get_settings().app_password and not security.check_setup_code(body.setup_code):
        raise HTTPException(403, "This server already has data. Enter the setup password (your APP_PASSWORD) to claim it.")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Log in instead.")
    user = User(email=email, name=body.name.strip(), password_hash=security.hash_password(body.password), is_admin=first)
    db.add(user)
    db.flush()
    if legacy:
        _adopt_legacy(db, user)
    db.commit()
    security.set_session(response, user.id)
    return {"user": UserOut.model_validate(user, from_attributes=True)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    email = security.normalize_email(body.email)
    security.throttle(f"login:{_ip(request)}", limit=20, window=300)
    security.throttle(f"login:{email}", limit=8, window=300)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not security.verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Email or password is not right.")
    security.set_session(response, user.id)
    return {"user": UserOut.model_validate(user, from_attributes=True)}


@router.post("/logout")
def logout(response: Response):
    security.clear_session(response)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.put("/password")
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    security.throttle(f"pw:{user.id}", limit=8, window=300)
    if not security.verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "Your current password is not right.")
    user.password_hash = security.hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.delete("/account", status_code=204)
def delete_account(body: DeleteAccountIn, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    security.throttle(f"pw:{user.id}", limit=8, window=300)
    if not security.verify_password(body.password, user.password_hash):
        raise HTTPException(401, "That password is not right.")
    for lead in db.scalars(select(Lead).where(Lead.user_id == user.id)):
        db.delete(lead)
    for profile in db.scalars(select(BusinessProfile).where(BusinessProfile.user_id == user.id)):
        db.delete(profile)
    for row in db.scalars(select(KV).where(KV.key.like(f"u{user.id}:%"))):
        db.delete(row)
    db.delete(user)
    db.commit()
    security.clear_session(response)
