"""History. Anything a person might later ask "who did that?" about goes through record(), which also passes it on to
the systems and channels that asked to hear about it."""

from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import topics
from app.domain.models import Event, Partner, User


@dataclass(frozen=True)
class Actor:
    type: str  # user|agent|partner|customer|system
    name: str
    user_id: Optional[int] = None

    @classmethod
    def user(cls, user: User) -> "Actor":
        return cls("user", user.name, user.id)

    @classmethod
    def agent(cls, key: str) -> "Actor":
        from app.automation.registry import AGENTS

        return cls("agent", AGENTS[key].name if key in AGENTS else key)

    @classmethod
    def partner(cls, partner: Partner) -> "Actor":
        return cls("partner", partner.company)

    @classmethod
    def customer(cls, name: Optional[str]) -> "Actor":
        return cls("customer", name or "Customer")


SYSTEM = Actor("system", "System")


def record(
    db: Session, entity_type: str, entity_id: int, verb: str, text: str, actor: Actor = SYSTEM, **data: Any
) -> Event:
    event = Event(
        entity_type=entity_type,
        entity_id=entity_id,
        verb=verb,
        text=text,
        actor_type=actor.type,
        actor_name=actor.name,
        data=data,
    )
    db.add(event)
    db.flush()
    topics.announce(db, event)
    return event


def history(db: Session, entity_type: str, entity_id: int, limit: int = 200) -> list[Event]:
    return list(
        db.scalars(
            select(Event)
            .where(Event.entity_type == entity_type, Event.entity_id == entity_id)
            .order_by(Event.created_at.desc(), Event.id.desc())
            .limit(limit)
        )
    )
