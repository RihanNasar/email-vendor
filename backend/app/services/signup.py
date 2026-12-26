"""Opening an account from the website, and getting back in after forgetting a password.

Nothing is stored until the address is confirmed. A login somebody claimed without owning the address would be
let into the next company that adds that address to its team.
"""

import logging
import smtplib
import time
from datetime import timedelta
from typing import Any, Optional

import jwt
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.security import hash_password
from app.domain import plans, settings_store
from app.domain.events import Actor, record
from app.domain.models import Membership, User
from app.mail import system
from app.services import workspaces

log = logging.getLogger(__name__)
CONFIRM_HOURS, RESET_HOURS = 24, 2


def is_open() -> bool:
    return settings.signup_enabled and system.ready()


def _seal(db: Session, purpose: str, hours: int, **claims: Any) -> str:
    # `aud` keeps these from ever passing as a session, or one kind as the other.
    body = {**claims, "aud": purpose, "exp": int(time.time()) + hours * 3600}
    return jwt.encode(body, settings_store.app_secret(db), algorithm="HS256")


def _open(db: Session, purpose: str, token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings_store.app_secret(db), algorithms=["HS256"], audience=purpose)
    except jwt.PyJWTError:
        raise HTTPException(400, "This link has expired or is not complete. Ask for a new one.") from None


def send_link(to: str, subject: str, text: str, path: str) -> Optional[str]:
    """The link, only where mail is not really sent."""
    link = f"{settings.public_app_url.rstrip('/')}{path}"
    body = (
        f"{text}\n\n{link}\n\nIf you did not ask for this, you can ignore this email. Nothing happens without the link."
    )
    try:
        system.send(to, subject, body)
    except (OSError, smtplib.SMTPException) as exc:
        log.error("System mail failed: %s", type(exc).__name__)
        raise HTTPException(503, "We could not send the email just now. Please try again in a few minutes.") from None
    return link if system.pretend() else None


def start(db: Session, *, company: str, name: str, email: str, plan: str, interval: str) -> Optional[str]:
    """Says the same whether or not the address has an account, so nobody can find out who uses this."""
    if not is_open():
        raise HTTPException(403, "Sign-up is not open here. Ask the team that runs this for an account.")
    email = email.strip().lower()
    if workspaces.by_login(db, email):
        text = f"You already have a {settings.app_name} account with this address. Sign in here, or choose a new password there."
        return send_link(email, "You already have an account", text, "/sign-in")
    token = _seal(db, "signup", CONFIRM_HOURS, company=company, name=name, email=email, plan=plan, interval=interval)
    text = (
        f"Hello {name},\n\nOpen this link within {CONFIRM_HOURS} hours to choose a password and start your free trial."
    )
    return send_link(email, "Confirm your email", text, f"/welcome#{token}")


def look(db: Session, token: str) -> dict[str, Any]:
    return _open(db, "signup", token)


def finish(db: Session, token: str, password: str) -> Membership:
    claims = _open(db, "signup", token)
    if not is_open():
        raise HTTPException(403, "Sign-up is not open here any more.")
    if workspaces.by_login(db, claims["email"]):
        raise HTTPException(409, "This account is already set up. Sign in with your email and password.")
    workspace = workspaces.create(db, claims["company"])
    workspace.plan, workspace.trial_ends_at = "trial", utcnow() + timedelta(days=plans.TRIAL_DAYS)
    who = {"login": claims["email"], "name": claims["name"]}
    try:
        member = workspaces.add_person(db, workspace.id, **who, password=password, role="owner", temporary=False)
    except IntegrityError:  # pressed twice
        db.rollback()
        raise HTTPException(409, "This account is already set up. Sign in with your email and password.") from None
    company = settings_store.company(db)
    company.signature_name = claims["name"]
    settings_store.save_company(db, company)
    record(db, "workspace", 0, "created", f"{claims['name']} started a free trial", Actor.user(member.user))
    db.commit()
    return member


def forgot(db: Session, email: str) -> Optional[tuple[str, str, str, str]]:
    """The mail to send, if any. Sent after we have answered, so the wait does not tell who has an account."""
    if not system.ready():
        raise HTTPException(503, "Ask an owner or admin of your company to set a new password for you.")
    user = workspaces.by_login(db, email)
    if user is None or not user.active or "@" not in user.login:
        return None
    # The version changes with the password, so a link works once.
    token = _seal(db, "reset", RESET_HOURS, user=user.id, ver=user.session_version)
    text = f"Hello {user.name},\n\nOpen this link within {RESET_HOURS} hours to choose a new password."
    return user.login, "Choose a new password", text, f"/reset#{token}"


def reset(db: Session, token: str, password: str) -> User:
    claims = _open(db, "reset", token)
    user = db.get(User, claims["user"])
    if user is None or not user.active or user.session_version != claims["ver"]:
        raise HTTPException(400, "This link has been used already. Ask for a new one.")
    user.password_hash, user.must_change_password = hash_password(password), False
    user.session_version += 1  # signs out everywhere
    db.commit()
    return user
