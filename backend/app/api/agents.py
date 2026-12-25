from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User

router = APIRouter()


@router.get("/agents", response_model=list[s.AgentOut])
def list_agents(db: Session = Depends(get_db), user: User = Depends(current_user)):
    raise NotImplementedError


@router.patch("/agents/{key}", response_model=s.AgentOut)
def update_agent(
    key: s.AgentKey, body: s.AgentPatch, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    """Owners only."""
    raise NotImplementedError


@router.get("/agents/activity", response_model=list[s.EventOut])
def agent_activity(
    limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)
):
    raise NotImplementedError
