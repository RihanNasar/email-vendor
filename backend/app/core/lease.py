import os
import secrets
from datetime import timedelta

from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError

from app.core.db import SessionLocal, utcnow
from app.domain.models import Lease

HOLDER = f"{os.getpid()}-{secrets.token_hex(4)}"


def acquire(name: str, seconds: int) -> bool:
    """True if this process may run `name` for the next `seconds`. Calling again extends it."""
    now = utcnow()
    with SessionLocal() as db:
        try:
            if db.get(Lease, name) is None:
                db.add(Lease(name=name, holder=HOLDER, expires_at=now + timedelta(seconds=seconds)))
                db.commit()
                return True
        except IntegrityError:
            db.rollback()
        won = db.execute(
            update(Lease)
            .where(Lease.name == name, or_(Lease.holder == HOLDER, Lease.expires_at < now))
            .values(holder=HOLDER, expires_at=now + timedelta(seconds=seconds))
        ).rowcount
        db.commit()
        return won == 1
