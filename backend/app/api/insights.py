from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.roles import permissions
from app.core.security import current_user
from app.domain import schemas as s
from app.domain.models import User
from app.services import actions, assistant, insights

router = APIRouter()


@router.get("/desk", response_model=s.DeskOut)
def desk(db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The home screen: everything that needs a person, most urgent first."""
    # Who may only look has nothing to do here, and sees what everyone sees.
    return insights.desk(db, permissions(user.role) or None)


@router.get("/reports", response_model=s.ReportOut)
def report(days: int = Query(90, ge=7, le=730), db: Session = Depends(get_db), user: User = Depends(current_user)):
    return insights.report(db, days)


@router.get("/search", response_model=list[s.SearchHit])
def search(
    q: str = Query(min_length=2),
    limit: int = Query(20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """References, companies, subjects, container and B/L numbers."""
    return insights.search(db, q, limit)


@router.post("/ask", response_model=s.AskOut)
def ask(body: s.AskIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Answers a question from the workspace data. Read-only."""
    answer = assistant.ask(db, body.question, permissions(user.role))
    db.commit()  # the record of what the AI call cost
    return answer


@router.post("/ask/act", response_model=s.ActionDone)
def act(body: s.AskAction, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A person pressed the button for something the assistant suggested."""
    done = actions.carry_out(db, body, user)
    db.commit()
    return done
