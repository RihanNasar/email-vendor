import hashlib
import hmac
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import timedelta
from typing import Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.roles import PERMISSIONS, ROLES, permissions
from app.domain import plans
from app.domain.models import Membership, User, Workspace
from app.domain.settings_store import app_secret

_bearer = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    # bcrypt only reads 72 bytes and newer versions refuse longer input.
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], hashed.encode())
    except ValueError:
        return False


# Checked when the login does not exist, so the answer takes equally long either way.
_DUMMY_HASH = hash_password("no such user")


def authenticate(user: Optional[User], password: str) -> bool:
    ok = verify_password(password, user.password_hash if user else _DUMMY_HASH)
    return bool(ok and user and user.active)


SUPPORT_HOURS = 2


def issue_token(db: Session, user: User, workspace_id: int, *, support: bool = False) -> str:
    """support: a platform admin looking into a client's workspace, view only and not for long."""
    now = int(time.time())
    hours = SUPPORT_HOURS if support else settings.session_hours
    claims = {
        "sub": str(user.id),
        "ws": workspace_id,
        "ver": user.session_version,
        "iat": now,
        "exp": now + hours * 3600,
    }
    if support:
        claims["support"] = True
    return jwt.encode(
        claims,
        app_secret(db),
        algorithm="HS256",
    )


def current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Applied to every route except login, setup, health, signed files and /public."""
    unauthorized = HTTPException(401, "Please sign in again")
    if credentials is None:
        raise unauthorized
    try:
        claims = jwt.decode(credentials.credentials, app_secret(db), algorithms=["HS256"])
        user = db.get(User, int(claims["sub"]))
        workspace_id = int(claims["ws"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise unauthorized from None
    if user is None or not user.active or claims.get("ver") != user.session_version:
        raise unauthorized
    workspace = db.get(Workspace, workspace_id)
    membership = db.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.workspace_id == workspace_id)
    )
    visiting = request.state.support = bool(claims.get("support") and user.platform_admin)
    if workspace and visiting:  # view only, also for someone who has a role there
        user.role, membership = "viewer", None
    elif workspace and workspace.active and membership and membership.active and not claims.get("support"):
        user.role = membership.role
    else:
        raise unauthorized
    tenancy.use(db, workspace_id)
    path = request.url.path
    own_account = path.endswith("/auth/password") and not visiting
    if user.must_change_password and not own_account and not path.endswith("/me"):
        raise HTTPException(403, "Choose a new password first")
    # The assistant only looks things up, so a viewer may ask it.
    changes = request.method not in ("GET", "HEAD", "OPTIONS") and not path.endswith("/api/v1/ask")
    if user.role == "viewer" and changes and not own_account:
        raise HTTPException(403, "Your account can view but not change things")
    paying = "/billing" in path or "/auth/" in path or "/platform/" in path
    if request.method not in ("GET", "HEAD", "OPTIONS") and not paying and plans.ended(workspace):
        over = "Your free trial has ended" if workspace.plan == "trial" else "Your subscription has ended"
        raise HTTPException(402, f"{over}. Everything is still here. Choose a plan in Settings to carry on.")
    if membership and (membership.last_seen_at is None or utcnow() - membership.last_seen_at > timedelta(minutes=5)):
        membership.last_seen_at = utcnow()
        db.commit()
    return user


def refuse_without(user: User, permission: str) -> None:
    if permission not in permissions(user.role):
        label = ROLES[user.role].label if user.role in ROLES else user.role
        raise HTTPException(403, f"Your role ({label}) does not cover this: {PERMISSIONS[permission].lower()}")


def allowed(permission: str) -> Callable[..., User]:
    """Depends(allowed("manage")): only for people whose role has this permission."""

    def check(user: User = Depends(current_user)) -> User:
        refuse_without(user, permission)
        return user

    return check


def changes_need(permission: str) -> Callable[..., None]:
    """For a whole router: everyone may read, changing needs the permission."""

    def check(request: Request, user: User = Depends(current_user)) -> None:
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            refuse_without(user, permission)

    return check


def platform_admin(user: User = Depends(current_user)) -> User:
    if not user.platform_admin or user.role == "viewer":
        raise HTTPException(403, "Only the team that runs this platform can do this")
    return user


# --- Signed file links: usable in <img> and <iframe>, which cannot send a login header ---

FILE_LINK_SECONDS = 6 * 3600


def _file_signature(secret: str, file_id: int, expires: int) -> str:
    return hmac.new(secret.encode(), f"file:{file_id}:{expires}".encode(), hashlib.sha256).hexdigest()[:40]


def file_url(db: Session, file_id: int) -> str:
    # Rounded so the address stays the same for a while and browsers can cache it.
    expires = (int(time.time()) // 3600 + 1) * 3600 + FILE_LINK_SECONDS
    return f"/api/v1/files/{file_id}?e={expires}&s={_file_signature(app_secret(db), file_id, expires)}"


def check_file_link(db: Session, file_id: int, expires: int, signature: str) -> bool:
    expected = _file_signature(app_secret(db), file_id, expires)
    return expires > time.time() and hmac.compare_digest(expected.encode(), signature.encode())


# --- Rate limits for the endpoints anyone can reach ---


class RateLimiter:
    """Per process. Enough to stop password guessing; not meant to absorb a flood."""

    def __init__(self, limit: int, seconds: int):
        self.limit, self.seconds = limit, seconds
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        if len(self.hits) > 10_000:
            self.hits = defaultdict(deque, {k: v for k, v in self.hits.items() if v and now - v[-1] < self.seconds})
        window = self.hits[key]
        while window and now - window[0] > self.seconds:
            window.popleft()
        if len(window) >= self.limit:
            raise HTTPException(429, "Too many attempts. Wait a few minutes and try again.")
        window.append(now)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


login_limiter = RateLimiter(limit=10, seconds=300)
# Per login whatever the address, because the address can be faked behind some proxies.
login_total_limiter = RateLimiter(limit=60, seconds=300)
# Sending mail to an address somebody typed: few, so it cannot be used to pester people.
signup_limiter = RateLimiter(limit=6, seconds=3600)
public_limiter = RateLimiter(limit=120, seconds=60)
public_write_limiter = RateLimiter(limit=20, seconds=60)


def public_access(request: Request) -> None:
    public_limiter.check(client_ip(request))
    if request.method != "GET":
        public_write_limiter.check(client_ip(request))
