"""Sign-in, first-run setup, and the team."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.automation import config as agent_config  # noqa: F401  (registers agent names for events)
from app.core import tenancy
from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.roles import ROLES, permissions
from app.core.security import (
    allowed,
    authenticate,
    client_ip,
    current_user,
    hash_password,
    issue_token,
    login_limiter,
    login_total_limiter,
    verify_password,
)
from app.domain import schemas as s
from app.domain import settings_store
from app.domain.events import Actor, record
from app.domain.models import Membership, Partner, Shipment, Thread, User, Workspace
from app.services import billing, insights, workspaces

router = APIRouter()


def _memberships(db: Session, user: User) -> list[Membership]:
    """The companies this login can work in, the last one used first."""
    rows = db.scalars(
        select(Membership)
        .join(Membership.workspace)
        .where(Membership.user_id == user.id, Membership.active.is_(True), Workspace.active.is_(True))
        .options(joinedload(Membership.workspace), joinedload(Membership.user))
    ).all()
    return sorted(rows, key=lambda m: (m.last_seen_at or datetime.min, -m.id), reverse=True)


def _session(db: Session, membership: Membership) -> s.SessionOut:
    return s.SessionOut(
        token=issue_token(db, membership.user, membership.workspace_id), user=workspaces.user_out(membership)
    )


@router.get("/auth/status", response_model=s.AuthStatus)
def auth_status(db: Session = Depends(get_db)):
    return s.AuthStatus(needs_setup=db.scalar(select(func.count(User.id))) == 0)


@router.post("/auth/setup", response_model=s.SessionOut)
def setup(body: s.SetupIn, request: Request, db: Session = Depends(get_db)):
    """Creates the first company, its owner, and with that the person who runs the platform.
    Closed for good once any user exists."""
    login_limiter.check(f"setup:{client_ip(request)}")
    if db.scalar(select(func.count(User.id))):
        raise HTTPException(409, "This workspace is already set up. Sign in instead.")
    workspace = workspaces.create(db, body.company_name)
    membership = workspaces.add_person(
        db, workspace.id, login=body.login, name=body.name, password=body.password, role="owner", temporary=False
    )
    membership.user.platform_admin = True
    company = settings_store.company(db)
    company.signature_name = body.name
    settings_store.save_company(db, company)
    db.commit()
    return _session(db, membership)


@router.post("/auth/login", response_model=s.SessionOut)
def login(body: s.LoginIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(f"{client_ip(request)}:{body.login.lower()}")
    login_total_limiter.check(body.login.lower())
    user = workspaces.by_login(db, body.login)
    if not authenticate(user, body.password):
        raise HTTPException(401, "That login and password do not match")
    memberships = _memberships(db, user)
    if not memberships:
        raise HTTPException(403, "This login is not part of an active workspace. Ask whoever invited you.")
    return _session(db, memberships[0])


@router.post("/auth/switch", response_model=s.SessionOut)
def switch_workspace(body: s.SwitchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Another company this login works for. The old token keeps working for the old one."""
    membership = next((m for m in _memberships(db, user) if m.workspace_id == body.workspace_id), None)
    if membership is None:
        raise HTTPException(404, "You are not part of that company")
    membership.last_seen_at = utcnow()  # the next sign-in opens this one
    db.commit()
    return _session(db, membership)


@router.post("/auth/password", response_model=s.SessionOut)
def change_password(body: s.PasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Signs out every other device and returns a fresh session for this one."""
    login_limiter.check(f"password:{user.id}")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is not right")
    if body.new_password == body.current_password:
        raise HTTPException(400, "Choose a password you have not used here before")
    membership = _membership(db, user.id)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.session_version += 1
    db.commit()
    return _session(db, membership)


def _choice(m: Membership) -> s.WorkspaceChoice:
    return s.WorkspaceChoice(id=m.workspace_id, name=m.workspace.name, role=m.role)


@router.get("/me", response_model=s.MeOut)
def me(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    here = tenancy.required(db)
    memberships = _memberships(db, user)
    mine = None if request.state.support else next(m for m in memberships if m.workspace_id == here)
    if mine:
        user_out = workspaces.user_out(mine)
    else:  # support: looking in from outside
        user_out = s.UserOut(
            id=user.id, login=user.login, name=user.name, role="viewer", active=True, last_seen_at=None,
            must_change_password=user.must_change_password,
        )  # fmt: skip
    return s.MeOut(
        user=user_out,
        workspace=_choice(mine)
        if mine
        else s.WorkspaceChoice(id=here, name=db.get(Workspace, here).name, role="viewer"),
        workspaces=sorted((_choice(m) for m in memberships), key=lambda c: c.name.lower()),
        permissions=sorted(permissions(user.role)),
        platform_admin=user.platform_admin,
        plan=billing.standing(db.get(Workspace, here)),
        support=mine is None,
        company=settings_store.company(db),
        ai_enabled=bool(settings.openai_api_key),
        mailbox_connected=settings_store.mailbox(db).connected,
        pending_approvals=insights.pending_approvals(db, permissions(user.role) or None),
        has_shipments=bool(db.scalar(select(Shipment.id).limit(1))),
        has_data=bool(db.scalar(select(Thread.id).limit(1)) or db.scalar(select(Partner.id).limit(1))),
    )


# --- The team ---


@router.get("/roles", response_model=list[s.RoleOut])
def list_roles(user: User = Depends(current_user)):
    return [
        s.RoleOut(key=key, label=role.label, description=role.description, permissions=sorted(role.can))
        for key, role in ROLES.items()
    ]


def _team(db: Session) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership)
            .join(Membership.user)
            .where(Membership.workspace_id == tenancy.required(db))
            .options(joinedload(Membership.user))
            .order_by(Membership.active.desc(), User.name)
        )
    )


def _membership(db: Session, user_id: int) -> Membership:
    row = db.scalar(
        select(Membership).where(Membership.user_id == user_id, Membership.workspace_id == tenancy.required(db))
    )
    if row is None:
        raise HTTPException(404, "No such team member")
    return row


def _may_touch_owners(user: User) -> None:
    if user.role != "owner":
        raise HTTPException(403, "Only an owner can add, change or remove owners")


@router.get("/team", response_model=list[s.UserOut])
def list_team(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [workspaces.user_out(m) for m in _team(db)]


@router.post("/team", response_model=s.MemberAdded)
def add_member(body: s.UserIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    """Someone who already has a login keeps their own password; they just get this company added."""
    if body.role == "owner":
        _may_touch_owners(user)
    if body.role != "viewer":
        billing.room_for_one_more(db)
    existing = workspaces.by_login(db, body.login) is not None
    member = workspaces.add_person(
        db, tenancy.required(db), login=body.login, name=body.name, password=body.password, role=body.role
    )
    label = ROLES[body.role].label
    record(db, "workspace", 0, "member_added", f"Added {member.user.name} as {label}", Actor.user(user))
    db.commit()
    return s.MemberAdded(**workspaces.user_out(member).model_dump(), existing_login=existing)


@router.patch("/team/{user_id}", response_model=s.UserOut)
def update_member(
    user_id: int, body: s.UserPatch, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)
):
    member = _membership(db, user_id)
    if "owner" in (member.role, body.role):
        _may_touch_owners(user)
    loses_owner = member.role == "owner" and (body.role not in (None, "owner") or body.active is False)
    if loses_owner:
        others = db.scalar(
            select(func.count(Membership.id))
            .join(Membership.user)
            .where(
                Membership.workspace_id == member.workspace_id,
                Membership.role == "owner",
                Membership.active.is_(True),
                Membership.id != member.id,
                User.active.is_(True),
            )
        )
        if not others:
            raise HTTPException(409, "A workspace needs at least one owner")
    counted = member.active and member.role != "viewer"
    will_count = (member.active if body.active is None else body.active) and (body.role or member.role) != "viewer"
    if will_count and not counted:
        billing.room_for_one_more(db)
    if body.name is not None or body.new_password:
        _check_only_ours(db, member, user)
    if body.name is not None:
        member.user.name = body.name
    if body.role is not None:
        member.role = body.role
    if body.active is not None:
        member.active = body.active
    if body.new_password:
        member.user.password_hash = hash_password(body.new_password)
        member.user.must_change_password = member.user_id != user.id
        member.user.session_version += 1
    record(db, "workspace", 0, "member_updated", f"Updated {member.user.name}'s account", Actor.user(user))
    db.commit()
    return workspaces.user_out(member)


def _check_only_ours(db: Session, member: Membership, user: User) -> None:
    """Resetting the password of someone who also works elsewhere would open that other company's workspace."""
    if member.user_id == user.id:
        return
    elsewhere = db.scalar(
        select(func.count(Membership.id)).where(
            Membership.user_id == member.user_id, Membership.workspace_id != member.workspace_id
        )
    )
    if elsewhere or member.user.platform_admin:
        raise HTTPException(409, "They use this login for another company too, so only they can change it")
