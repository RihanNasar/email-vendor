"""Keeps each client company's data apart.

Every table that belongs to a client has a workspace_id (models.Owned). A session works for one workspace, and this
module adds "and only this workspace" to every query it runs and stamps every row it writes. Nobody has to remember
to filter, and a query that does not know which workspace it is for fails instead of answering with everyone's data.

    requests       core.security.current_user calls use(db, workspace_id) after checking the login
    public links   the service looks the token up inside everywhere(db), then calls use()
    worker         with scope(workspace_id): every session opened inside belongs to that workspace
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Optional

from sqlalchemy import event
from sqlalchemy.orm import ORMExecuteState, Session, with_loader_criteria

_scope: ContextVar[Optional[int]] = ContextVar("workspace_id", default=None)
_KEY, _EVERYWHERE = "workspace_id", "everywhere"


class NoWorkspace(RuntimeError):
    """A bug: client data was touched without saying whose."""


def current(db: Session) -> Optional[int]:
    return db.info.get(_KEY) or _scope.get()


def required(db: Session) -> int:
    workspace_id = current(db)
    if workspace_id is None:
        raise NoWorkspace("This session does not know which workspace it works for")
    return workspace_id


def use(db: Session, workspace_id: int) -> None:
    """From here on this session belongs to one workspace. It cannot move to another while it holds rows."""
    before = db.info.get(_KEY)
    if before is not None and before != workspace_id:
        db.expunge_all()
    db.info[_KEY] = workspace_id


@contextmanager
def scope(workspace_id: int) -> Iterator[None]:
    token = _scope.set(workspace_id)
    try:
        yield
    finally:
        _scope.reset(token)


def scoped() -> int:
    """The workspace of the surrounding scope()."""
    workspace_id = _scope.get()
    if workspace_id is None:
        raise NoWorkspace("Not inside tenancy.scope()")
    return workspace_id


@contextmanager
def everywhere(db: Session) -> Iterator[None]:
    """Reads across workspaces: finding whose link was opened, counting for the platform page. Keep it small."""
    before = db.info.get(_EVERYWHERE)
    db.info[_EVERYWHERE] = True
    try:
        yield
    finally:
        db.info[_EVERYWHERE] = before


def _owned():
    from app.domain.models import Owned

    return Owned


@event.listens_for(Session, "do_orm_execute")
def _only_this_workspace(state: ORMExecuteState) -> None:
    if state.is_column_load or state.session.info.get(_EVERYWHERE):
        return
    if not (state.is_select or state.is_update or state.is_delete):
        return
    owned = _owned()
    workspace_id = current(state.session)
    if workspace_id is None:
        if any(issubclass(m.class_, owned) for m in state.all_mappers):
            raise NoWorkspace(f"Query without a workspace: {', '.join(m.class_.__name__ for m in state.all_mappers)}")
        # Not in the result, but perhaps in a join or a subquery: matches nothing.
        workspace_id = -1
    state.statement = state.statement.options(
        with_loader_criteria(owned, lambda cls: cls.workspace_id == workspace_id, include_aliases=True)
    )


@event.listens_for(Session, "before_flush")
def _stamp(db: Session, _context, _instances) -> None:
    owned = _owned()
    for row in db.new:
        if isinstance(row, owned):
            workspace_id = required(db)
            if row.workspace_id is None:
                row.workspace_id = workspace_id
            elif row.workspace_id != workspace_id:
                raise NoWorkspace(f"{type(row).__name__} belongs to another workspace")
    for row in (*db.dirty, *db.deleted):
        if isinstance(row, owned) and row.workspace_id != required(db):
            raise NoWorkspace(f"{type(row).__name__} belongs to another workspace")
