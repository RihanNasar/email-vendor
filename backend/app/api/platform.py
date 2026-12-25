"""For whoever runs FortunePro for several companies: add clients, see how they are doing, switch them off."""

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.db import get_db, to_naive_utc, utcnow
from app.core.security import current_user, issue_token, platform_admin
from app.domain import plans
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import User, Workspace
from app.services import workspaces

router = APIRouter(dependencies=[Depends(platform_admin)])


def _get(db: Session, workspace_id: int) -> Workspace:
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(404, "No such client")
    return workspace


@router.get("/platform/workspaces", response_model=list[s.WorkspaceOut])
def list_workspaces(db: Session = Depends(get_db)):
    return workspaces.overview(db)


@router.post("/platform/workspaces", response_model=s.WorkspaceCreated)
def create_workspace(body: s.WorkspaceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The client and its first owner. The session moves to the new workspace, so nothing lands in ours."""
    actor = Actor.user(user)
    existing = workspaces.by_login(db, body.owner_login) is not None
    workspace = workspaces.create(db, body.name)
    workspace.ai_budget_usd, workspace.note = body.ai_budget_usd, body.note
    workspaces.add_person(
        db, workspace.id, login=body.owner_login, name=body.owner_name, password=body.owner_password, role="owner"
    )
    record(db, "workspace", 0, "created", f"{actor.name} set up this workspace", actor)
    db.commit()
    out = next(w for w in workspaces.overview(db) if w.id == workspace.id)
    return s.WorkspaceCreated(**out.model_dump(), owner_existing_login=existing)


@router.patch("/platform/workspaces/{workspace_id}", response_model=s.WorkspaceOut)
def update_workspace(
    workspace_id: int, body: s.WorkspacePatch, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    workspace = _get(db, workspace_id)
    if body.active is False and workspace_id == tenancy.required(db):
        raise HTTPException(409, "You are working in this one right now. Switch to another first.")
    sent = body.model_dump(exclude_unset=True)
    if sent.get("plan") and workspace.subscription_status in plans.PAYING:
        raise HTTPException(409, "They pay by card. End that subscription first.")
    if sent.get("plan") == "trial" and "trial_ends_at" not in sent:
        sent["trial_ends_at"] = utcnow() + timedelta(days=plans.TRIAL_DAYS)
    if sent.get("trial_ends_at"):
        sent["trial_ends_at"] = to_naive_utc(sent["trial_ends_at"])
    for field, value in sent.items():
        if field in ("name", "active", "plan") and value is None:
            continue
        setattr(workspace, field, value)
    db.commit()
    return next(w for w in workspaces.overview(db) if w.id == workspace_id)


@router.post("/platform/workspaces/{workspace_id}/open", response_model=s.TokenOut)
def open_workspace(workspace_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """To help a client. View only, and the client sees in their own history that it happened."""
    workspace = _get(db, workspace_id)
    actor = Actor.user(user)
    tenancy.use(db, workspace.id)
    record(db, "workspace", 0, "support_opened", f"{actor.name} opened this workspace to help. View only.", actor)
    db.commit()
    return s.TokenOut(token=issue_token(db, user, workspace.id, support=True))
