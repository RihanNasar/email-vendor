from datetime import timedelta

import pytest

from app.automation import config as agent_config
from app.automation import runner
from app.core.db import utcnow
from app.domain import models as m
from tests import ops

API = "/api/v1/agents"


def drafts(db, author, **kw):
    db.expire_all()
    return db.query(m.OutboxItem).filter_by(author=author, **kw).order_by(m.OutboxItem.id).all()


def run(db):
    runner.run_all(db)


def ago(**kw):
    return utcnow() - timedelta(**kw)


# --- API --------------------------------------------------------------------------------------


def test_list_with_stats(client, db, owner):
    def item(status, **kw):
        kw = {"author": "intake", "title": "t", "subject": "s", "body": "b", "sent_at": utcnow(), **kw}
        db.add(m.OutboxItem(status=status, **kw))

    item("pending")
    item("sent")  # by itself
    item("sent", decided_by_id=owner.id)
    item("sent", decided_by_id=owner.id, original_body="first")
    item("sent", decided_by_id=owner.id, sent_at=ago(days=40))
    item("dismissed", decided_by_id=owner.id)
    item("dismissed")  # overtaken by events
    db.commit()
    agents = {a["key"]: a for a in client.get(API).json()}
    assert len(agents) == 18
    a = agents["intake"]
    names = ("pending", "sent_30d", "approved_unedited_30d", "approved_edited_30d", "dismissed_30d")
    assert [a[n] for n in names] == [1, 3, 1, 1, 1]
    assert agents["triage"]["pending"] == 0 and agents["rate_chaser"]["options"] == {
        "after_hours": 6,
        "max_reminders": 2,
    }


def test_change(client, db):
    out = client.patch(f"{API}/rate_chaser", json={"mode": "auto", "options": {"after_hours": 12}}).json()
    assert out["mode"] == "auto" and out["options"] == {"after_hours": 12, "max_reminders": 2}
    assert client.patch(f"{API}/invoice_auditor", json={"mode": "auto"}).status_code == 400
    assert client.patch(f"{API}/rate_chaser", json={"options": {"speed": 1}}).status_code == 400
    assert client.patch(f"{API}/nobody", json={"mode": "off"}).status_code == 422


def test_only_owners_change_agents(anon, db):
    from app.core import security
    from tests.conftest import make_user

    token = security.issue_token(db, make_user(db, "operator", "m@example.com"), 1)
    headers = {"Authorization": f"Bearer {token}"}
    assert anon.get(API, headers=headers).status_code == 200
    assert anon.patch(f"{API}/intake", json={"mode": "auto"}, headers=headers).status_code == 403


def test_activity(client, db):
    shipment = ops.shipment(db, free_days=7, free_time_from=ops.days(-6))
    run(db)
    out = client.get(f"{API}/activity").json()
    assert out[0]["entity_id"] == shipment.id and out[0]["actor_name"] == "Free-time watch"
    agents = {a["key"]: a for a in client.get(API).json()}
    assert agents["free_time_watch"]["last_activity"]["id"] == out[0]["id"]


# --- Rate chaser --------------------------------------------------------------------------------


@pytest.fixture
def request_(db):
    quote = m.Quote(ref="Q-1001", kind="freight", stage="sourcing", origin="Shanghai", destination="Jeddah")
    row = m.RateRequest(quote=quote, partner=ops.partner(db), status="sent", sent_at=ago(hours=7))
    db.add(row)
    db.commit()
    return row


def test_silent_vendors_are_reminded_once_per_round(db, request_):
    run(db)
    run(db)
    (draft,) = drafts(db, "rate_chaser")
    assert draft.kind == "rate_reminder" and draft.status == "pending" and "7 hours" in draft.reason
    # Only a reminder that was really sent counts.
    assert request_.reminder_count == 0
    draft.status, request_.reminder_count, request_.last_reminder_at = "sent", 1, utcnow()
    db.commit()
    run(db)
    assert len(drafts(db, "rate_chaser")) == 1
    request_.last_reminder_at = ago(hours=7)
    db.commit()
    run(db)
    assert len(drafts(db, "rate_chaser")) == 2


@pytest.mark.parametrize(
    "change",
    [
        lambda r: setattr(r, "sent_at", ago(hours=2)),
        lambda r: setattr(r, "status", "answered"),
        lambda r: setattr(r, "reminder_count", 2),
        lambda r: setattr(r, "respond_by", ago(days=2)),
        lambda r: setattr(r.quote, "stage", "won"),
    ],
)
def test_no_reminder_when_there_is_no_reason(db, request_, change):
    change(request_)
    db.commit()
    run(db)
    assert drafts(db, "rate_chaser") == []


def test_no_reminder_to_somebody_who_wrote(db, request_):
    thread = m.Thread(subject="x", quote=request_.quote, partner=request_.partner)
    thread.messages.append(m.Message(direction="in", from_email="ops@gulfline.example"))
    db.add(thread)
    db.commit()
    run(db)
    assert drafts(db, "rate_chaser") == []


def test_a_reminder_is_withdrawn_when_they_answer(db, request_):
    run(db)
    request_.status = "answered"
    db.commit()
    run(db)
    (draft,) = drafts(db, "rate_chaser")
    assert draft.status == "dismissed" and draft.error


def test_an_agent_that_is_off_does_nothing(db, request_):
    agent_config.save(db, "rate_chaser", mode_="off")
    db.commit()
    run(db)
    assert drafts(db, "rate_chaser") == []


def test_one_broken_agent_leaves_the_others_working(db, request_, monkeypatch):
    def explode(db):
        db.add(m.Event())  # would break the next commit
        raise RuntimeError("boom")

    monkeypatch.setattr(runner, "JOBS", {"document_chaser": explode, "rate_chaser": runner.rate_chaser})
    run(db)
    assert len(drafts(db, "rate_chaser")) == 1


# --- The others ------------------------------------------------------------------------------------------


def test_missing_documents_before_arrival(db):
    soon = ops.shipment(db, customer=ops.customer(db), contact_email="sara@alnoor.example", eta=ops.days(3))
    ops.shipment(db, contact_email="x@y.example", eta=ops.days(20))
    run(db)
    run(db)
    (draft,) = drafts(db, "document_chaser")
    assert draft.shipment_id == soon.id and "in 3 days" in draft.reason
    draft.status, draft.sent_at = "sent", ago(days=1)
    db.commit()
    run(db)
    assert len(drafts(db, "document_chaser")) == 1
    draft.sent_at = ago(days=3)
    db.commit()
    run(db)
    assert len(drafts(db, "document_chaser")) == 2


def test_quotes_without_an_answer(db):
    quote = m.Quote(ref="Q-1", kind="freight", stage="quoted", sent_at=ago(days=3), contact_email="omar@acme.com")
    quote.sell_total, quote.viewed_at = 2450, ago(days=1)
    expired = m.Quote(ref="Q-2", kind="freight", stage="quoted", sent_at=ago(days=3), contact_email="b@acme.com")
    expired.valid_until = ops.days(-1)
    db.add_all([quote, expired])
    db.commit()
    run(db)
    run(db)
    (draft,) = drafts(db, "quote_followup")
    assert draft.quote_id == quote.id and "3 days" in draft.reason and "opened" in draft.reason
    quote.stage = "won"
    db.commit()
    run(db)
    assert drafts(db, "quote_followup")[0].status == "dismissed"


def test_free_time_warns_once_per_step(db):
    shipment = ops.shipment(db, free_days=7, free_time_from=ops.days(-4), demurrage_per_day=100, currency="USD")

    def said():
        db.expire_all()
        rows = db.query(m.Event).filter_by(entity_type="shipment", verb="free_time").order_by(m.Event.id)
        return [e.text for e in rows]

    run(db)
    run(db)
    assert len(said()) == 1 and "in 2 days" in said()[0]
    shipment.free_time_from = ops.days(-9)
    db.commit()
    run(db)
    run(db)
    assert len(said()) == 2 and "3 days ago" in said()[1] and "300" in said()[1]


def test_overcharged_invoices_get_a_draft_that_always_waits(db):
    who = ops.partner(db)
    job = ops.job(db, who)
    invoice = ops.bill(db, who, [("Ocean freight", 2000), ("THC", 600)], shipment=job)
    ops.bill(db, who, [("Ocean freight", 1850), ("THC", 600)], number="INV-2", shipment=ops.job(db, who))
    run(db)
    run(db)
    (draft,) = drafts(db, "invoice_auditor")
    assert (draft.invoice_id, draft.kind, draft.status) == (invoice.id, "invoice_dispute", "pending")
    assert "150" in draft.reason


def test_the_website_names_the_agents_there_are():
    """The website sorts them by how far they may go, and has to stay true when that changes."""
    from pathlib import Path

    from app.automation.registry import AGENTS, ALWAYS_ASK_KINDS

    text = (Path(__file__).parents[2] / "frontend/src/features/website/crew.tsx").read_text()
    quiet, ask, trust = text.split("title: ")[2:5] if text.count("title: ") > 3 else text.split("title: ")[1:4]
    for part, modes in ((quiet, ("off", "auto")), (ask, ("off", "ask")), (trust, ("off", "ask", "auto"))):
        named = {a.name for a in AGENTS.values() if a.allowed_modes == modes}
        assert all(f'["{name}"' in part for name in named), named
    assert sum(text.count(f'["{a.name}"') for a in AGENTS.values()) == len(AGENTS) and {"quote", "invoice_dispute", "rate_request"} <= ALWAYS_ASK_KINDS
