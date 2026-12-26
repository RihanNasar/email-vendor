from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from app.automation import config
from app.automation.registry import AGENTS
from app.core.db import get_db, utcnow
from app.core.security import allowed, current_user
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import Event, OutboxItem, User
from app.services import billing

router = APIRouter()

_MODE_TEXT = {"off": "off", "ask": "asking first", "auto": "automatic"}


def _agents(db: Session, only: Optional[str] = None) -> list[s.AgentOut]:
    since = utcnow() - timedelta(days=30)
    item = OutboxItem

    def count(*conditions):
        return func.coalesce(func.sum(case((and_(*conditions), 1), else_=0)), 0)

    by_person = item.decided_by_id.is_not(None)
    sent = (item.status == "sent", item.sent_at >= since)
    stats = {
        row[0]: list(map(int, row[1:]))
        for row in db.execute(
            select(
                item.author,
                count(item.status == "pending"),
                count(*sent),
                count(*sent, by_person, item.original_body.is_(None)),
                count(*sent, by_person, item.original_body.is_not(None)),
                # Without a person behind it, it was withdrawn because events overtook it.
                count(item.status == "dismissed", by_person, item.updated_at >= since),
            )
            .where(item.author != "user")
            .group_by(item.author)
        )
    }
    latest = select(func.max(Event.id)).where(Event.actor_type == "agent").group_by(Event.actor_name)
    last = {e.actor_name: e for e in db.scalars(select(Event).where(Event.id.in_(latest)))}
    result = []
    for key, spec in AGENTS.items():
        if only and key != only:
            continue
        pending, sent_30d, unedited, edited, dismissed = stats.get(key, [0] * 5)
        result.append(
            s.AgentOut(
                key=key,
                name=spec.name,
                description=spec.description,
                mode=config.mode(db, key),
                allowed_modes=list(spec.allowed_modes),
                options=config.options(db, key),
                option_labels=spec.option_labels,
                pending=pending,
                sent_30d=sent_30d,
                approved_unedited_30d=unedited,
                approved_edited_30d=edited,
                dismissed_30d=dismissed,
                last_activity=last.get(spec.name),
            )
        )
    return result


@router.get("/agents", response_model=list[s.AgentOut])
def list_agents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _agents(db)


@router.patch("/agents/{key}", response_model=s.AgentOut)
def update_agent(
    key: s.AgentKey, body: s.AgentPatch, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))
):
    before = config.mode(db, key)
    if body.mode == "auto" and before != "auto" and "ask" in AGENTS[key].allowed_modes:
        billing.need(db, "auto_send")
    try:
        config.save(db, key, mode_=body.mode, options_=body.options)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    name, after = AGENTS[key].name, config.mode(db, key)
    if after != before:
        record(db, "workspace", 0, "agent", f"Set {name} to {_MODE_TEXT[after]}", Actor.user(user), agent=key)
    if body.options:
        record(db, "workspace", 0, "agent", f"Changed the settings of {name}", Actor.user(user), agent=key)
    db.commit()
    return _agents(db, key)[0]


@router.get("/agents/activity", response_model=list[s.EventOut])
def agent_activity(
    limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)
):
    return db.scalars(select(Event).where(Event.actor_type == "agent").order_by(Event.id.desc()).limit(limit)).all()
