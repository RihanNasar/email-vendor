"""Small checks shared by services, so bad input gets a friendly 400 instead of a database error."""

from typing import Any, Optional, TypeVar

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import Base
from app.domain.models import Membership, User

M = TypeVar("M", bound=Base)


def _works_here(db: Session, user: User) -> bool:
    """Logins are shared between workspaces, so unlike everything else they are not filtered by themselves."""
    here = select(Membership.id).where(
        Membership.user_id == user.id, Membership.workspace_id == tenancy.required(db), Membership.active.is_(True)
    )
    return db.scalar(here) is not None


def linked(db: Session, model: type[M], id_: Optional[int], name: str) -> Optional[M]:
    """The row an id in a request body points to. None stays None."""
    if id_ is None:
        return None
    row = db.get(model, id_)
    if isinstance(row, User) and not _works_here(db, row):
        row = None
    if row is None:
        raise HTTPException(400, f"That {name} no longer exists")
    return row


def fit(model: type[Base], values: dict[str, Any], *, truncate: bool = False) -> dict[str, Any]:
    """PostgreSQL refuses text that is longer than its column or has NUL bytes in it; SQLite takes both."""
    result = {}
    for key, value in values.items():
        if isinstance(value, str):
            value = value.replace("\x00", "")
            column = model.__table__.columns.get(key)
            limit = getattr(column.type, "length", None) if column is not None else None
            if limit and len(value) > limit:
                if not truncate:
                    raise HTTPException(400, f"{key.replace('_', ' ').capitalize()} can be up to {limit} characters")
                value = value[:limit]
        result[key] = value
    return result
