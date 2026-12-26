"""Client companies and the people in them."""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import utcnow
from app.core.security import hash_password
from app.domain import schemas as s
from app.domain import settings_store
from app.domain.models import AICall, Membership, Message, OutboxItem, Quote, Setting, Shipment, User, Workspace


def by_login(db: Session, login: str) -> Optional[User]:
    return db.scalar(select(User).where(func.lower(User.login) == login.strip().lower()))


def create(db: Session, name: str) -> Workspace:
    """The session works for the new workspace afterwards."""
    workspace = Workspace(name=name.strip())
    db.add(workspace)
    db.flush()
    tenancy.use(db, workspace.id)
    company = settings_store.company(db)
    company.company_name = workspace.name
    settings_store.save_company(db, company)
    return workspace


def add_person(
    db: Session, workspace_id: int, *, login: str, name: str, password: Optional[str], role: str, temporary: bool = True
) -> Membership:
    """A login that exists already keeps its own name and password, and gets this workspace added."""
    user = by_login(db, login)
    if user is None:
        if not password:
            raise HTTPException(400, "Give them a first password of at least 10 characters")
        user = User(
            login=login.strip().lower(),
            name=name,
            password_hash=hash_password(password),
            must_change_password=temporary,
        )
        db.add(user)
        db.flush()
    membership = db.scalar(
        select(Membership).where(Membership.workspace_id == workspace_id, Membership.user_id == user.id)
    )
    if membership:
        raise HTTPException(409, "Someone with that email is already on the team")
    membership = Membership(workspace_id=workspace_id, user=user, role=role)
    db.add(membership)
    db.flush()
    return membership


def user_out(membership: Membership) -> s.UserOut:
    user = membership.user
    return s.UserOut(
        id=user.id,
        login=user.login,
        name=user.name,
        role=membership.role,
        active=membership.active and user.active,
        must_change_password=user.must_change_password,
        last_seen_at=membership.last_seen_at,
    )


def month_start(now: Optional[datetime] = None) -> datetime:
    return (now or utcnow()).replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def overview(db: Session) -> list[s.WorkspaceOut]:
    """For the platform page: how much each client uses, never what is in it."""
    since, month = utcnow() - timedelta(days=30), month_start()

    def per_workspace(value, column, after, *where) -> dict[int, float]:
        model = column.class_
        query = select(model.workspace_id, value).where(column >= after, *where).group_by(model.workspace_id)
        return {k: v or 0 for k, v in db.execute(query).all()}

    with tenancy.everywhere(db):
        mails = per_workspace(func.count(Message.id), Message.sent_at, since)
        quotes = per_workspace(func.count(Quote.id), Quote.created_at, since)
        shipments = per_workspace(func.count(Shipment.id), Shipment.created_at, since)
        agent = per_workspace(func.count(OutboxItem.id), OutboxItem.sent_at, since, OutboxItem.author != "user")
        spent = per_workspace(func.sum(AICall.cost_usd), AICall.created_at, month)
        mailboxes = dict(
            db.execute(select(Setting.workspace_id, Setting.value).where(Setting.key == "mailbox_status")).all()
        )
    people = dict(
        db.execute(
            select(Membership.workspace_id, func.count(Membership.id))
            .where(Membership.active.is_(True))
            .group_by(Membership.workspace_id)
        ).all()
    )
    seen = dict(
        db.execute(
            select(Membership.workspace_id, func.max(Membership.last_seen_at)).group_by(Membership.workspace_id)
        ).all()
    )
    return [
        s.WorkspaceOut(
            id=w.id,
            name=w.name,
            active=w.active,
            ai_budget_usd=w.ai_budget_usd,
            note=w.note,
            plan=w.plan,
            trial_ends_at=w.trial_ends_at,
            subscription_status=w.subscription_status,
            created_at=w.created_at,
            people=people.get(w.id, 0),
            last_seen_at=seen.get(w.id),
            mails_30d=mails.get(w.id, 0),
            quotes_30d=quotes.get(w.id, 0),
            shipments_30d=shipments.get(w.id, 0),
            agent_mails_30d=agent.get(w.id, 0),
            ai_cost_month_usd=round(spent.get(w.id, 0), 2),
            mailbox_error=(mailboxes.get(w.id) or {}).get("last_error"),
            mailbox_synced_at=(mailboxes.get(w.id) or {}).get("last_sync_at"),
        )
        for w in db.scalars(select(Workspace).order_by(Workspace.active.desc(), Workspace.name))
    ]
