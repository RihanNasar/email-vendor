"""Sign-in, first-run setup, and the team."""

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.automation import config as agent_config  # noqa: F401  (registers agent names for events)
from app.core.config import settings
from app.core.db import get_db
from app.core.security import (
    authenticate,
    client_ip,
    current_user,
    hash_password,
    issue_token,
    login_limiter,
    login_total_limiter,
    owner_only,
    verify_password,
)
from app.domain import schemas as s
from app.domain import settings_store
from app.domain.events import Actor, record
from app.domain.models import OutboxItem, Partner, Thread, User

router = APIRouter()


def _by_login(db: Session, login: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.login) == login.strip().lower()))


@router.get("/auth/status", response_model=s.AuthStatus)
def auth_status(db: Session = Depends(get_db)):
    return s.AuthStatus(needs_setup=db.scalar(select(func.count(User.id))) == 0)


@router.post("/auth/setup", response_model=s.SessionOut)
def setup(body: s.SetupIn, request: Request, db: Session = Depends(get_db)):
    """Creates the first owner. Closed for good once any user exists."""
    login_limiter.check(f"setup:{client_ip(request)}")
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(409, "This workspace is already set up. Sign in instead.")
    user = User(login=body.login.lower(), name=body.name, role="owner", password_hash=hash_password(body.password))
    db.add(user)
    company = settings_store.company(db)
    company.company_name = body.company_name
    company.signature_name = body.name
    settings_store.save_company(db, company)
    db.commit()
    return s.SessionOut(token=issue_token(db, user), user=user)


@router.post("/auth/login", response_model=s.SessionOut)
def login(body: s.LoginIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(f"{client_ip(request)}:{body.login.lower()}")
    login_total_limiter.check(body.login.lower())
    user = _by_login(db, body.login)
    if not authenticate(user, body.password):
        raise HTTPException(401, "That login and password do not match")
    return s.SessionOut(token=issue_token(db, user), user=user)


@router.post("/auth/password", response_model=s.SessionOut)
def change_password(body: s.PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Signs out every other device and returns a fresh session for this one."""
    login_limiter.check(f"password:{user.id}")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is not right")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password you have not used here before")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.session_version += 1
    db.commit()
    return s.SessionOut(token=issue_token(db, user), user=user)


@router.get("/me", response_model=s.MeOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return s.MeOut(
        user=user,
        company=settings_store.company(db),
        ai_enabled=bool(settings.openai_api_key),
        mailbox_connected=settings_store.mailbox(db).connected,
        pending_approvals=db.scalar(select(func.count(OutboxItem.id)).where(OutboxItem.status == "pending")) or 0,
        has_data=bool(db.scalar(select(Thread.id).limit(1)) or db.scalar(select(Partner.id).limit(1))),
    )


@router.get("/team", response_model=list[s.UserOut])
def list_team(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.active.desc(), User.name)).all()


@router.post("/team", response_model=s.UserOut)
def add_member(body: s.UserIn, user: User = Depends(owner_only), db: Session = Depends(get_db)):
    if _by_login(db, body.login):
        raise HTTPException(409, "Someone with that email is already on the team")
    member = User(
        login=body.login.lower(),
        name=body.name,
        role=body.role,
        password_hash=hash_password(body.password),
        must_change_password=True,
    )
    db.add(member)
    db.flush()
    record(db, "workspace", 0, "member_added", f"Added {member.name} as {member.role}", Actor.user(user))
    db.commit()
    return member


@router.patch("/team/{user_id}", response_model=s.UserOut)
def update_member(user_id: int, body: s.UserPatch, user: User = Depends(owner_only), db: Session = Depends(get_db)):
    member = db.get(User, user_id)
    if member is None:
        raise HTTPException(404, "No such team member")
    loses_owner = member.role == "owner" and (body.role not in (None, "owner") or body.active is False)
    if loses_owner:
        others = db.scalar(
            select(func.count(User.id)).where(User.role == "owner", User.active.is_(True), User.id != member.id)
        )
        if not others:
            raise HTTPException(409, "A workspace needs at least one owner")
    if body.name is not None:
        member.name = body.name
    if body.role is not None:
        member.role = body.role
    if body.active is not None and body.active != member.active:
        member.active = body.active
        member.session_version += 1
    if body.new_password:
        member.password_hash = hash_password(body.new_password)
        member.must_change_password = member.id != user.id
        member.session_version += 1
    record(db, "workspace", 0, "member_updated", f"Updated {member.name}'s account", Actor.user(user))
    db.commit()
    return member
