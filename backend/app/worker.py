"""Everything that happens without a click: sending, reading the mailbox, waking snoozed mail, running agents.

However many web processes run, one of them holds the lease and does this work. Sending has its own thread, so a slow
mailbox or a slow model never holds up an email that is due.
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import datetime
from typing import Optional

from sqlalchemy import update

from app.core import lease
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import settings_store
from app.domain.events import SYSTEM, record
from app.domain.models import Lease, Thread
from app.mail import intake, sender, sync
from app.mail.transport import MailboxError

log = logging.getLogger(__name__)

LEASE = "worker"
LEASE_SECONDS = 90  # longer than one send can take
SEND_EVERY = 2.0
AGENTS_EVERY = 60.0
SNOOZE_EVERY = 15.0
MAX_BACKOFF = 900.0


def wake_snoozed(db) -> int:
    """Commits. Snoozed conversations whose time has come are open again."""
    due = db.query(Thread).filter(Thread.state == "snoozed", Thread.snoozed_until <= utcnow()).all()
    for thread in due:
        thread.state, thread.snoozed_until, thread.unread = "open", None, True
        record(db, "thread", thread.id, "state", "Back from snooze", SYSTEM)
    db.commit()
    return len(due)


class Worker:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._leader = threading.Event()
        self._threads: list[threading.Thread] = []
        self._failures = 0
        self._next_sync = 0.0
        self._mailbox: Optional[tuple] = None

    def start(self) -> None:
        for name, loop in (("outbox", self._send_loop), ("background", self._background_loop)):
            thread = threading.Thread(target=loop, name=f"worker-{name}", daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        self._stop.set()
        for thread in self._threads:
            thread.join(timeout=10)
        # An email may still be on its way. Then the lease runs out by itself, so nobody takes over too early.
        if self._leader.is_set() and not any(t.is_alive() for t in self._threads):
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
                    with SessionLocal() as db:
                        sender.deliver_due(db, keep_going=self._renew)
            except Exception:
                log.exception("Sending failed")
                self._stop.wait(5)
            self._stop.wait(SEND_EVERY)

    # --- Everything else ---

    def _background_loop(self) -> None:
        def soon(job: Callable[[], None], every: float) -> list:
            return [0.0, every, job]

        jobs = [soon(self._wake, SNOOZE_EVERY), soon(self._sync, 1.0), soon(self._agents, AGENTS_EVERY)]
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

    @staticmethod
    def _wake() -> None:
        with SessionLocal() as db:
            wake_snoozed(db)

    @staticmethod
    def _agents() -> None:
        from app.automation import runner

        with SessionLocal() as db:
            runner.run_all(db)

    def _sync(self) -> None:
        """Runs every second, but only looks in the mailbox when it is time or somebody asked."""
        if settings.mail_transport == "console" or not settings.enable_email_monitoring:
            return
        with SessionLocal() as db:
            box = settings_store.mailbox(db)
            status = settings_store.get(db, "mailbox_status") or {}
            asked = settings_store.get(db, "sync_requested")
        if not box.connected:
            return
        identity = (box.email_address, box.password, box.imap_server, box.imap_port)
        if identity != self._mailbox:  # somebody just fixed the settings: do not make them wait
            self._mailbox, self._failures, self._next_sync = identity, 0, 0.0
        tried = status.get("last_try_at") or status.get("last_sync_at")
        if time.monotonic() < self._next_sync and not (asked and (not tried or asked > tried)):
            return

        started = utcnow()
        error = None
        try:
            sync.sync_mailbox(stop=lambda: self._stop.is_set() or not self._leader.is_set())
            with SessionLocal() as db:
                intake.retry_unprocessed(db)
            self._failures = 0
        except MailboxError as exc:
            error = str(exc)
        except Exception:
            log.exception("Reading the mailbox failed")
            error = "Something went wrong while reading your mailbox. Trying again shortly."
        if error:
            self._failures += 1
        wait = settings.email_check_interval * 2 ** min(self._failures, 10)
        self._next_sync = time.monotonic() + (min(wait, MAX_BACKOFF) if error else settings.email_check_interval)
        self._save_status(started, error, identity)

    @staticmethod
    def _save_status(started: datetime, error: Optional[str], identity: tuple) -> None:
        with SessionLocal() as db:
            box = settings_store.mailbox(db)
            if identity != (box.email_address, box.password, box.imap_server, box.imap_port):
                return  # about another mailbox
            status = dict(settings_store.get(db, "mailbox_status") or {})
            status |= {"last_error": error, "last_try_at": started.isoformat()}
            if not error:
                status["last_sync_at"] = utcnow().isoformat()
            settings_store.put(db, "mailbox_status", status)
            db.commit()
