from fastapi import APIRouter, HTTPException, Request, Response

from .. import security
from ..schemas import LoginIn

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/status")
def status(request: Request):
    return {
        "required": security.auth_required(),
        "authenticated": (not security.auth_required()) or security.has_valid_session(request),
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    if not security.auth_required():
        return {"ok": True}
    security.throttle(request.client.host if request.client else "unknown")
    if not security.check_password(body.password):
        raise HTTPException(401, "That password is not right.")
    security.set_session(response)
    return {"ok": True}


@router.post("/logout")
def logout(response: Response):
    security.clear_session(response)
    return {"ok": True}
