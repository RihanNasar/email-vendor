"""Everything that happens without a click: sending, reading mailboxes, waking snoozed mail, running agents.

However many web processes run, one of them holds the lease and does this work, for every client company. Each company's
mail is sent and read as a job of its own, a few at a time, so one with a slow or broken mailbox never holds up the rest.
Sending and reading use separate threads: a slow model never delays an email that is due.
"""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy import or_, select, update

from app.core import lease, tenancy
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import plans, settings_store
from app.domain.events import SYSTEM, record
from app.domain.models import Connection, Delivery, Incoming, Lease, OutboxItem, Thread, Workspace
from app.mail import intake, sender, sync
from app.mail.transport import MailboxError
from app.services import carriers, connections, whatsapp

log = logging.getLogger(__name__)

LEASE = "worker"
LEASE_SECONDS = 90  # longer than one send can take
SEND_EVERY = 2.0
SYNC_EVERY = 1.0
AGENTS_EVERY = 60.0
SNOOZE_EVERY = 15.0
MAX_BACKOFF = 900.0
CONNECT_EVERY = 5.0
TRACK_EVERY = 60.0
CHAT_EVERY = 2.0
SENDERS, READERS, CALLERS, TRACKERS, CHATTERS = 4, 6, 4, 3, 4  # companies served at the same time


def wake_snoozed(db) -> int:
    """Commits. Snoozed conversations whose time has come are open again."""
    due = db.query(Thread).filter(Thread.state == "snoozed", Thread.snoozed_until <= utcnow()).all()
    for thread in due:
        thread.state, thread.snoozed_until, thread.unread = "open", None, True
        record(db, "thread", thread.id, "state", "Back from snooze", SYSTEM)
    db.commit()
    return len(due)


def active_workspaces() -> list[int]:
    with SessionLocal() as db:
        rows = db.scalars(select(Workspace).where(Workspace.active.is_(True)).order_by(Workspace.id)).all()
        return [w.id for w in rows if not plans.ended(w)]


def _workspaces_with_mail() -> list[int]:
    """One cheap query, so a hundred quiet companies cost nothing."""
    due = (OutboxItem.status == "scheduled") & (OutboxItem.send_at <= utcnow())
    query = (
        select(OutboxItem.workspace_id)
        .join(Workspace, Workspace.id == OutboxItem.workspace_id)
        .where(Workspace.active.is_(True), or_(due, OutboxItem.status == "sending"))
        .distinct()
    )
    with SessionLocal() as db, tenancy.everywhere(db):
        due_for = set(db.scalars(query))
    return [i for i in active_workspaces() if i in due_for]


def _with_connections(which, *, due: bool = False) -> list[int]:
    query = select(Connection.workspace_id).where(
        Connection.active.is_(True),
        or_(Connection.next_try_at.is_(None), Connection.next_try_at <= utcnow()),
        which,
    )
    if due:
        query = query.join(Delivery, Delivery.connection_id == Connection.id).where(Delivery.status == "pending")
    with SessionLocal() as db, tenancy.everywhere(db):
        wanted = set(db.scalars(query.distinct()))
    return [i for i in active_workspaces() if i in wanted] if wanted else []


def _with_chats() -> list[int]:
    query = select(Incoming.workspace_id).where(
        or_(
            Incoming.status == "stored",
            (Incoming.status == "pending") & or_(Incoming.next_try_at.is_(None), Incoming.next_try_at <= utcnow()),
        )
    )
    with SessionLocal() as db, tenancy.everywhere(db):
        wanted = set(db.scalars(query.distinct()))
    return [i for i in active_workspaces() if i in wanted] if wanted else []


class _Pool:
    """Runs one job per company at a time, and never two for the same one."""

    def __init__(self, size: int, name: str):
        self._executor = ThreadPoolExecutor(size, thread_name_prefix=f"worker-{name}")
        self._busy: set[int] = set()
        self._lock = threading.Lock()

    def submit(self, workspace_id: int, job: Callable[[], None]) -> None:
        with self._lock:
            if workspace_id in self._busy:
                return
            self._busy.add(workspace_id)

        def run() -> None:
            try:
                with tenancy.scope(workspace_id):
                    job()
            except Exception:
                log.exception("Background work failed for workspace %s", workspace_id)
            finally:
                with self._lock:
                    self._busy.discard(workspace_id)

        try:
            self._executor.submit(run)
        except RuntimeError:  # shutting down
            with self._lock:
                self._busy.discard(workspace_id)

    def idle(self) -> bool:
        with self._lock:
            return not self._busy

    def close(self, seconds: float) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
        end = time.monotonic() + seconds
        while not self.idle() and time.monotonic() < end:
            time.sleep(0.05)


@dataclass
class _Mailbox:
    """How reading one company's mailbox is going."""

    identity: Optional[tuple] = None
    failures: int = 0
    next_try: float = 0.0


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._leader = threading.Event()
        self._threads: list[threading.Thread] = []
        self._mailboxes: dict[int, _Mailbox] = {}
        self._senders, self._readers = _Pool(SENDERS, "send"), _Pool(READERS, "read")
        # Other people's systems can be slow, so telling them things and asking them things never wait for each other.
        self._callers, self._trackers = _Pool(CALLERS, "connect"), _Pool(TRACKERS, "track")
        self._chatters = _Pool(CHATTERS, "chat")

    def start(self) -> None:
        for name, loop in (("outbox", self._send_loop), ("background", self._background_loop)):
            thread = threading.Thread(target=loop, name=f"worker-{name}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=10)
        self._senders.close(10)
        self._readers.close(10)
        self._callers.close(5)
        self._trackers.close(5)
        self._chatters.close(5)
        # An email may still be on its way. Then the lease runs out by itself, so nobody takes over too early.
        if self._leader.is_set() and not any(t.is_alive() for t in self._threads) and self._senders.idle():
            self._release()

    @staticmethod
    def _release() -> None:
        try:
            with SessionLocal() as db:
                db.execute(
                    update(Lease).where(Lease.name == LEASE, Lease.holder == lease.HOLDER).values(expires_at=utcnow())
                )
                db.commit()
        except Exception:
            log.exception("Could not hand over the background work")

    # --- Sending, and staying in charge ---

    def _renew(self) -> bool:
        if self._stop.is_set():
            return False
        if lease.acquire(LEASE, LEASE_SECONDS):
            self._leader.set()
        else:
            self._leader.clear()
        return self._leader.is_set()

    def _send_loop(self) -> None:
        while not self._stop.is_set():
            try:
                if self._renew():
                    for workspace_id in _workspaces_with_mail():
                        self._senders.submit(workspace_id, self._deliver)
            except Exception:
                log.exception("Sending failed")
                self._stop.wait(5)
            self._stop.wait(SEND_EVERY)

    def _deliver(self) -> None:
        with SessionLocal() as db:
            sender.deliver_due(db, keep_going=self._renew)

    # --- Everything else ---

    def _background_loop(self) -> None:
        def soon(job: Callable[[], None], every: float) -> list:
            return [0.0, every, job]

        jobs = [
            soon(self._wake, SNOOZE_EVERY),
            soon(self._sync, SYNC_EVERY),
            soon(self._agents, AGENTS_EVERY),
            soon(self._connect, CONNECT_EVERY),
            soon(self._track, TRACK_EVERY),
            soon(self._chat, CHAT_EVERY),
        ]
        while not self._stop.wait(1):
            if not self._leader.is_set():
                continue
            for job in jobs:
                if time.monotonic() < job[0] or self._stop.is_set():
                    continue
                try:
                    job[2]()
                except Exception:
                    log.exception("Background work failed")
                job[0] = time.monotonic() + job[1]

    def _for_each(self, job: Callable) -> None:
        for workspace_id in active_workspaces():
            if self._stop.is_set():
                return
            try:
                with tenancy.scope(workspace_id), SessionLocal() as db:
                    job(db)
            except Exception:
                log.exception("Background work failed for workspace %s", workspace_id)

    def _wake(self) -> None:
        self._for_each(wake_snoozed)

    def _agents(self) -> None:
        from app.automation import runner

        self._for_each(runner.run_all)

    def _in_charge(self) -> bool:
        return self._leader.is_set() and not self._stop.is_set()

    def _connect(self) -> None:
        for workspace_id in _with_connections(Connection.kind != "carrier", due=True):
            self._callers.submit(workspace_id, self._tell)

    def _tell(self) -> None:
        with SessionLocal() as db:
            connections.deliver_due(db, keep_going=self._in_charge)

    def _track(self) -> None:
        for workspace_id in _with_connections(Connection.kind == "carrier"):
            self._trackers.submit(workspace_id, self._ask)

    def _ask(self) -> None:
        with SessionLocal() as db:
            carriers.run(db, keep_going=self._in_charge)

    def _chat(self) -> None:
        for workspace_id in _with_chats():
            self._chatters.submit(workspace_id, self._take_in)

    def _take_in(self) -> None:
        with SessionLocal() as db:
            whatsapp.take_in(db, keep_going=self._in_charge)

    def _sync(self) -> None:
        if settings.mail_transport == "console" or not settings.enable_email_monitoring:
            return
        for workspace_id in active_workspaces():
            self._readers.submit(workspace_id, self._sync_one)

    def _sync_one(self) -> None:
        """Asked every second, but only looks in the mailbox when it is time or somebody asked."""
        state = self._mailboxes.setdefault(tenancy.scoped(), _Mailbox())
        with SessionLocal() as db:
            box = settings_store.mailbox(db)
            status = settings_store.get(db, "mailbox_status") or {}
            asked = settings_store.get(db, "sync_requested")
        if not box.connected:
            return
        identity = box.identity
        if identity != state.identity:  # somebody just fixed the settings: do not make them wait
            state.identity, state.failures, state.next_try = identity, 0, 0.0
        tried = status.get("last_try_at") or status.get("last_sync_at")
        if time.monotonic() < state.next_try and not (asked and (not tried or asked > tried)):
            return

        started = utcnow()
        error = None
        try:
            sync.sync_mailbox(stop=lambda: self._stop.is_set() or not self._leader.is_set())
            with SessionLocal() as db:
                intake.retry_unprocessed(db)
            state.failures = 0
        except MailboxError as exc:
            error = str(exc)
        except Exception:
            log.exception("Reading the mailbox failed")
            error = "Something went wrong while reading your mailbox. Trying again shortly."
        if error:
            state.failures += 1
        wait = settings.email_check_interval * 2 ** min(state.failures, 10)
        state.next_try = time.monotonic() + (min(wait, MAX_BACKOFF) if error else settings.email_check_interval)
        self._save_status(started, error, identity)

    @staticmethod
    def _save_status(started: datetime, error: Optional[str], identity: tuple) -> None:
        with SessionLocal() as db:
            box = settings_store.mailbox(db)
            if identity != box.identity:
                return  # about another mailbox
            status = dict(settings_store.get(db, "mailbox_status") or {})
            status |= {"last_error": error, "last_try_at": started.isoformat()}
            if not error:
                status["last_sync_at"] = utcnow().isoformat()
            settings_store.put(db, "mailbox_status", status)
            db.commit()
