from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pymongo.errors import DuplicateKeyError

from .. import security
from ..config import get_settings
from ..models import User
from ..schemas import DeleteAccountIn, LoginIn, PasswordIn, SignupIn, UserOut
from ..scope import current_user, get_db
from ..store import Db

router = APIRouter(prefix="/api/auth", tags=["auth"])

LEGACY_KEYS = ("openai_api_key", "anthropic_api_key", "llm_provider", "llm_model", "apollo_api_key", "followup_gaps", "invite_check_days", "closeout_days")


def _ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.get("/status")
def status(request: Request, db: Db = Depends(get_db)):
    user = db.get_user(security.session_user_id(request))
    first = db.count_users() == 0
    return {
        "authenticated": user is not None,
        "user": UserOut.model_validate(user, from_attributes=True) if user else None,
        "first_user": first,
        "signup_open": get_settings().signup_open or first,
        # Only the very first account on a server that already holds data needs the old APP_PASSWORD as a setup code.
        "needs_setup_code": first and bool(get_settings().app_password) and db.has_legacy_data(),
    }


@router.post("/signup")
def signup(body: SignupIn, request: Request, response: Response, db: Db = Depends(get_db)):
    security.throttle(f"signup:{_ip(request)}", limit=10, window=3600)
    email = security.normalize_email(body.email)
    if not security.valid_email(email):
        raise HTTPException(422, "That does not look like an email address.")
    first = db.count_users() == 0
    if not first and not get_settings().signup_open:
        raise HTTPException(403, "Sign-ups are closed.")
    legacy = first and db.has_legacy_data()
    if legacy and get_settings().app_password and not security.check_setup_code(body.setup_code):
        raise HTTPException(
            403,
            "That is not the setup password. It is the APP_PASSWORD value saved on your server (Render: Environment tab), "
            "not the new password you are choosing for your account.",
        )
    if db.find_user_by_email(email):
        raise HTTPException(409, "An account with this email already exists. Log in instead.")
    user = User(email=email, name=body.name.strip(), password_hash=security.hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except DuplicateKeyError:  # the unique email index caught a simultaneous signup with the same email
        raise HTTPException(409, "An account with this email already exists. Log in instead.") from None
    # The oldest account is the owner. Decided after the insert, so two simultaneous first signups cannot both win.
    if db.first_user_id() == user.id:
        user.is_admin = True
        if legacy:
            db.adopt_legacy(user.id, LEGACY_KEYS)
        db.commit()
    security.set_session(response, user.id)
    return {"user": UserOut.model_validate(user, from_attributes=True)}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Db = Depends(get_db)):
    email = security.normalize_email(body.email)
    security.throttle(f"login:{_ip(request)}", limit=20, window=300)
    security.throttle(f"login:{email}", limit=8, window=300)
    user = db.find_user_by_email(email)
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
def change_password(body: PasswordIn, user: User = Depends(current_user), db: Db = Depends(get_db)):
    security.throttle(f"pw:{user.id}", limit=8, window=300)
    if not security.verify_password(body.current_password, user.password_hash):
        raise HTTPException(401, "Your current password is not right.")
    user.password_hash = security.hash_password(body.new_password)
    db.commit()
    return {"ok": True}


@router.delete("/account", status_code=204)
def delete_account(body: DeleteAccountIn, response: Response, user: User = Depends(current_user), db: Db = Depends(get_db)):
    security.throttle(f"pw:{user.id}", limit=8, window=300)
    if not security.verify_password(body.password, user.password_hash):
        raise HTTPException(401, "That password is not right.")
    db.delete_account(user.id)
    security.clear_session(response)
