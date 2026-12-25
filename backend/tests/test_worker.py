import threading
import time
from datetime import timedelta

import pytest

from app import worker as worker_module
from app.core import lease, tenancy
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import models as m
from app.domain import settings_store
from app.mail import sync
from app.mail.transport import MailboxError
from app.worker import Worker
from tests.conftest import WORKSPACE
from tests.mail_servers import PASSWORD, imap_server, make_mail, smtp_server


def wait_for(check, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        with SessionLocal() as db:
            tenancy.use(db, WORKSPACE)
            if check(db):
                return True
        time.sleep(0.05)
    return False


def connect(db, **kw):
    settings_store.save_mailbox(db, email_address="us@fortunepro.com", password=PASSWORD, **kw)
    db.commit()


def test_the_whole_loop(db, owner):
    with imap_server() as (box, imap_port), smtp_server() as (out, smtp_port):
        connect(db, imap_server="localhost", imap_port=imap_port, smtp_server="localhost", smtp_port=smtp_port)
        box.add(make_mail(ref="<a@acme.com>"))
        db.add(m.Thread(subject="later", state="snoozed", snoozed_until=utcnow()))
        db.add(
            m.OutboxItem(status="scheduled", send_at=utcnow(), title="t", to_emails=["a@b.co"], subject="s", body="b")
        )
        db.commit()
        worker = Worker()
        worker.start()
        try:
            assert wait_for(lambda s: s.query(m.OutboxItem).one().status == "sent")
            assert wait_for(lambda s: s.query(m.Message).filter_by(message_ref="<a@acme.com>").count())
            assert wait_for(lambda s: (settings_store.get(s, "mailbox_status") or {}).get("last_sync_at"))
            assert wait_for(lambda s: not s.query(m.Thread).filter_by(state="snoozed").count())
            # Nobody waits half a minute after pressing "Check now".
            box.add(make_mail(ref="<b@acme.com>"))
            settings_store.put(db, "sync_requested", utcnow().isoformat())
            db.commit()
            assert wait_for(lambda s: s.query(m.Message).filter_by(message_ref="<b@acme.com>").count(), 10)
        finally:
            worker.stop()
        assert not any(t.is_alive() for t in worker._threads)
        assert len(out.mails) == 1
        db.expire_all()
        assert db.get(m.Lease, "worker").expires_at <= utcnow()  # the next process can start at once


def test_only_one_process_works(db, monkeypatch):
    db.add(m.Lease(name="worker", holder="another process", expires_at=utcnow() + timedelta(minutes=1)))
    db.add(m.OutboxItem(status="scheduled", send_at=utcnow(), title="t", to_emails=["a@b.co"], subject="s", body="b"))
    db.commit()
    worker = Worker()
    assert not worker._renew() and not worker._leader.is_set()
    monkeypatch.setattr(lease, "HOLDER", "another process")
    assert worker._renew()


def test_mailbox_errors_back_off_until_the_settings_change(db, scoped, monkeypatch):
    connect(db)
    calls = []

    def fail(stop):
        calls.append(1)
        raise MailboxError("The password was not accepted")

    monkeypatch.setattr(sync, "sync_mailbox", fail)
    worker = Worker()
    worker._leader.set()
    worker._sync_one()
    worker._sync_one()
    assert len(calls) == 1
    first = worker._mailboxes[WORKSPACE].next_try - time.monotonic()
    worker._mailboxes[WORKSPACE].next_try = 0
    worker._sync_one()
    assert worker._mailboxes[WORKSPACE].next_try - time.monotonic() > first * 1.5
    db.expire_all()
    assert settings_store.get(db, "mailbox_status")["last_error"] == "The password was not accepted"
    # Asked for by hand: try at once, but only once per click.
    settings_store.put(db, "sync_requested", utcnow().isoformat())
    db.commit()
    worker._sync_one()
    worker._sync_one()
    assert len(calls) == 3
    settings_store.save_mailbox(db, email_address="us@fortunepro.com", password="new one")
    db.commit()
    worker._sync_one()
    assert len(calls) == 4


@pytest.mark.parametrize("name, value", [("mail_transport", "console"), ("enable_email_monitoring", False)])
def test_when_the_mailbox_is_left_alone(db, monkeypatch, name, value):
    connect(db)
    monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(sync, "sync_mailbox", lambda stop: pytest.fail("should not look"))
    Worker()._sync()


def test_a_broken_job_does_not_stop_the_worker(db, monkeypatch):
    seen = []

    def explode():
        seen.append(1)
        raise RuntimeError("boom")

    monkeypatch.setattr(worker_module, "SNOOZE_EVERY", 0.1)
    monkeypatch.setattr(Worker, "_wake", lambda self: explode())
    worker = Worker()
    worker.start()
    try:
        assert wait_for(lambda s: len(seen) >= 2)
    finally:
        worker.stop()


def test_one_company_with_a_dead_mailbox_does_not_hold_up_another(db, monkeypatch):
    other = m.Workspace(name="Second company")
    paused = m.Workspace(name="Switched off", active=False)
    db.add_all([other, paused])
    db.commit()
    for workspace_id in (WORKSPACE, other.id, paused.id):
        with SessionLocal() as session:
            tenancy.use(session, workspace_id)
            settings_store.save_mailbox(session, email_address=f"{workspace_id}@example.com", password="x")
            session.commit()
    stuck, read = threading.Event(), []

    def fake_sync(stop):
        read.append(tenancy.scoped())
        if tenancy.scoped() == WORKSPACE:
            stuck.wait(10)

    monkeypatch.setattr(sync, "sync_mailbox", fake_sync)
    worker = Worker()
    worker.start()
    try:
        assert wait_for(lambda s: other.id in read and WORKSPACE in read, 8)
        assert read.count(WORKSPACE) == 1
        assert paused.id not in read
    finally:
        stuck.set()
        worker.stop()
