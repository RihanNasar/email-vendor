"""Settings, Connections: other systems, chat channels, shipping lines, and keys for systems that call us."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import get_db
from app.core.security import RateLimiter, allowed
from app.domain import schemas as s
from app.domain import topics
from app.domain.events import Actor
from app.domain.models import ApiKey, Connection, User
from app.services import billing, connections

router = APIRouter()
test_limiter = RateLimiter(limit=20, seconds=300)


@router.get("/connections/topics", response_model=list[s.TopicOut])
def list_topics(user: User = Depends(allowed("manage"))):
    return [s.TopicOut(key=k, label=v, alert=k in topics.ALERTS) for k, v in topics.TOPICS.items()]


@router.get("/connections", response_model=list[s.ConnectionOut])
def list_connections(db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    return [connections.to_out(db, c) for c in db.scalars(select(Connection).order_by(Connection.id))]


@router.post("/connections", response_model=s.ConnectionMade)
def add_connection(body: s.ConnectionIn, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    """For another system the answer holds the signing secret, this once."""
    if body.kind not in topics.CHAT:
        billing.need(db, "integrations")
    row = connections.save(db, None, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    secret = connections.unlock(db, row).get("signing_secret")
    return s.ConnectionMade(**connections.to_out(db, row).model_dump(), signing_secret=secret)


@router.patch("/connections/{connection_id}", response_model=s.ConnectionOut)
def change_connection(
    connection_id: int, body: s.ConnectionPatch, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))
):
    row = connections.get(db, connection_id)
    if body.active and row.kind not in topics.CHAT:
        billing.need(db, "integrations")
    connections.save(db, row, body.model_dump(exclude_unset=True), Actor.user(user))
    db.commit()
    return connections.to_out(db, row)


@router.delete("/connections/{connection_id}", response_model=s.Ok)
def remove_connection(connection_id: int, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    connections.remove(db, connections.get(db, connection_id), Actor.user(user))
    db.commit()
    return s.Ok()


@router.post("/connections/{connection_id}/test", response_model=s.MailboxTest)
def test_connection(connection_id: int, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    test_limiter.check(str(tenancy.required(db)))
    return connections.test(db, connections.get(db, connection_id))


@router.post("/connections/{connection_id}/retry", response_model=s.ConnectionOut)
def retry_refused(connection_id: int, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    """Send what they refused once more."""
    row = connections.get(db, connection_id)
    connections.retry(db, row, Actor.user(user))
    db.commit()
    return connections.to_out(db, row)


@router.post("/connections/{connection_id}/signing-secret", response_model=s.SigningSecret)
def new_signing_secret(connection_id: int, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    """The old one stops working at once."""
    value = connections.new_signing_secret(db, connections.get(db, connection_id), Actor.user(user))
    db.commit()
    return s.SigningSecret(signing_secret=value)


@router.get("/api-keys", response_model=list[s.ApiKeyOut])
def list_keys(db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    return db.scalars(select(ApiKey).where(ApiKey.active.is_(True)).order_by(ApiKey.id)).all()


@router.post("/api-keys", response_model=s.ApiKeyMade)
def make_key(body: s.ApiKeyIn, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    billing.need(db, "integrations")
    row, key = connections.create_key(db, body.name, body.can_write, Actor.user(user))
    db.commit()
    return s.ApiKeyMade(**s.ApiKeyOut.model_validate(row).model_dump(), key=key)


@router.delete("/api-keys/{key_id}", response_model=s.Ok)
def remove_key(key_id: int, db: Session = Depends(get_db), user: User = Depends(allowed("manage"))):
    connections.revoke_key(db, key_id, Actor.user(user))
    db.commit()
    return s.Ok()
