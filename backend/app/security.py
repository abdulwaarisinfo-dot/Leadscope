import hmac
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import get_settings

COOKIE = "ls_session"
_attempts: dict[str, deque] = defaultdict(deque)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(get_settings().secret_key, salt="leadscope-session")


def auth_required() -> bool:
    return bool(get_settings().app_password)


def check_password(candidate: str) -> bool:
    expected = get_settings().app_password
    return bool(expected) and hmac.compare_digest(candidate.encode(), expected.encode())


def throttle(ip: str, limit: int = 8, window: int = 300) -> None:
    now = time.time()
    q = _attempts[ip]
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
    q.append(now)


def set_session(response: Response) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE,
        _serializer().dumps({"v": 1}),
        max_age=s.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure,
        path="/",
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


def has_valid_session(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    try:
        _serializer().loads(token, max_age=get_settings().session_days * 86400)
        return True
    except BadSignature:
        return False


def require_auth(request: Request) -> None:
    if not auth_required():
        return
    if not has_valid_session(request):
        raise HTTPException(401, "Not signed in")
