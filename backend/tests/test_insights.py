from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.core.db import utcnow
from app.domain import models as m
from app.domain import outbox
from app.domain.events import SYSTEM, Actor, record
from app.main import app
from app.services import insights, invoices, shipments
from tests import ops
from tests.conftest import make_user, sign_in
from tests.ops import at, days

# Enough for a freight request to be priced.
FULL = {
    "mode": "sea",
    "origin": "Shanghai",
    "destination": "Jeddah",
    "destination_country": "Saudi Arabia",
    "commodity": "Tiles",
    "packages": "20 pallets",
    "weight_kg": 1000.0,
    "volume_cbm": 20.0,
    "equipment": "1 x 40HC",
    "ready_on": days(10),
    "incoterm": "FOB",
    "pickup_address": "Pudong",
}


def desk(db, group=None):
    items = insights.desk(db).items
    return [i for i in items if group is None or i.group == group]


def one(db):
    items = desk(db)
    assert len(items) == 1, [i.title for i in items]
    return items[0]


def ask(db, q, who, status="sent", hours=24, **kw):
    respond_by = utcnow() + timedelta(hours=hours)
    db.add(m.RateRequest(quote_id=q.id, partner_id=who.id, status=status, respond_by=respond_by, **kw))
    db.commit()
    db.refresh(q)


def thread(db, **kw):
    fields = {"subject": "Where is it?", "category": "status_check", "needs_reply": True, "contact_name": "Sara"}
    row = m.Thread(**{**fields, "reply_due_at": utcnow() - timedelta(hours=3), **kw})
    db.add(row)
    db.commit()
    return row


# --- Desk ---------------------------------------------------------------------------------


def test_empty_desk(client):
    out = client.get("/api/v1/desk").json()
    assert out["items"] == [] and out["quotes_open"] == 0 and out["median_quote_hours_30d"] is None


def test_overdue_reply(db):
    row = thread(db)
    thread(db, reply_due_at=utcnow() + timedelta(hours=1))
    thread(db, state="done")
    thread(db, needs_reply=False)
    item = one(db)
    assert (item.group, item.severity, item.title) == ("overdue", "over", "Reply to Sara")
    assert item.detail == "Where is it?, due 3 hours ago" and item.href == f"/inbox/{row.id}"


def test_quote_moves_through_the_desk_with_one_item_at_a_time(db):
    q = ops.quote(db, stage="new", weight_kg=None)
    item = one(db)
    assert item.action == "Ask the customer" and "missing" in item.detail and item.href == f"/quotes/{q.id}"

    for field, value in FULL.items():
        setattr(q, field, value)
    db.commit()
    assert one(db).action == "Ask vendors"

    a, b = ops.partner(db), ops.partner(db, "Red Sea")
    ask(db, q, a)
    ask(db, q, b)
    assert desk(db) == []  # their turn
    first = ops.offer(db, q, a, needs_review=True)
    assert one(db).title == "Check 1 rate for Q-1001"
    first.needs_review = False
    db.commit()
    assert desk(db) == []  # one more to come

    ops.offer(db, q, b, 2300.0)
    for r in q.rate_requests:
        r.status = "answered"
    db.commit()
    assert (one(db).action, one(db).group) == ("Compare 2 offers", "award")

    q.sell_total, q.selected_offer_id = 3000.0, first.id
    db.commit()
    item = one(db)
    assert (item.title, item.amount, item.currency) == ("Send the price for Q-1001", 3000.0, "USD")

    sending = m.OutboxItem(kind="quote", status="scheduled", title="Quote", subject="", body="", quote_id=q.id)
    db.add(sending)
    db.commit()
    assert desk(db) == []
    sending.status, q.stage, q.sent_at, q.valid_until = "sent", "quoted", utcnow(), days(1)
    db.commit()
    assert one(db).title == "Q-1001 expires tomorrow"
    q.valid_until = days(9)
    db.commit()
    assert desk(db) == []


def test_deadline_passed(db):
    q = ops.quote(db, stage="sourcing")
    a, b = ops.partner(db), ops.partner(db, "Red Sea")
    ask(db, q, a, "answered", hours=-1)
    ask(db, q, b, "viewed", hours=-1)
    assert one(db).action == "Ask more vendors"
    ops.offer(db, q, a)
    item = one(db)
    assert item.action == "Set the price" and "1 vendor did not answer" in item.detail


def test_late_mail_about_a_quote_is_not_listed_twice(db):
    q = ops.quote(db, stage="new")
    thread(db, category="quote_request", quote_id=q.id)
    item = one(db)
    assert item.key == f"quote-{q.id}" and item.severity == "over" and "reply was due 3 hours ago" in item.detail
    thread(db, category="question", quote_id=q.id)  # a different question needs its own answer
    assert len(desk(db)) == 2


def test_many_approvals_are_one_item(client, db):
    for i in range(5):
        db.add(m.OutboxItem(status="pending", title=f"Mail {i}", subject="", body="", author="rate_chaser"))
    db.add(m.OutboxItem(status="failed", title="Broken", subject="", body=""))
    db.commit()
    out = client.get("/api/v1/desk").json()
    assert [i["title"] for i in out["items"]] == ["1 email not sent", "5 emails to approve"]
    assert out["items"][1]["detail"] == "Mail 4; Mail 3; Mail 2 and 2 more" and out["pending_approvals"] == 5


def test_a_draft_in_approvals_replaces_the_quote_item(db):
    q = ops.quote(db, stage="new")
    db.add(m.OutboxItem(status="pending", kind="missing_info", title="Ask", subject="", body="", quote_id=q.id))
    db.commit()
    assert one(db).key == "approvals"


def test_shipment_problems_are_one_item_each(db):
    row = ops.shipment(db, free_days=3, free_time_from=days(-6), demurrage_per_day=100.0, eta=days(-7))
    row.status = "arrived"
    db.commit()
    item = one(db)
    assert item.title == f"{row.ref} is 4 days past free time"
    assert (item.amount, item.severity, item.detail) == (400.0, "over", "USD 400 so far")
    shipments.update(db, row, {"exception": "HS code mismatch"}, SYSTEM)
    db.commit()
    assert one(db).detail == "HS code mismatch"


def test_eta_passed_overdue_step_and_missing_papers(db):
    late = ops.shipment(db, eta=days(-2))
    shipments.complete_milestone(db, late, "departed", actor=SYSTEM)
    step = ops.shipment(db, etd=days(-1), eta=days(30))
    shipments.complete_milestone(db, step, "picked_up", actor=SYSTEM)
    papers = ops.shipment(db, eta=days(4))
    shipments.complete_milestone(db, papers, "departed", actor=SYSTEM)
    db.commit()
    titles = [i.title for i in desk(db, "shipments")]
    assert titles == [
        f"Has {late.ref} arrived?",
        f"Confirm departure: {step.ref}",
        f"4 documents missing for {papers.ref}",
    ]


def test_invoices_and_vendor_papers(db):
    who = ops.partner(db, insurance_expires_on=days(-1), license_expires_on=days(400))
    ops.partner(db, "Quiet", active=False, insurance_expires_on=days(-1))
    ops.bill(db, who, [("Ocean freight", 2100)], "I-1", shipment=ops.job(db, who, etd=days(60)))
    ops.bill(db, who, [("Storage", 10)], "I-2", due_on=days(2))
    ops.bill(db, who, [("Storage", 11)], "I-3", due_on=days(30))
    settled = ops.bill(db, who, [("Storage", 12)], "I-4", due_on=days(-3))
    invoices.update(db, settled, {"status": "paid"}, SYSTEM)
    db.commit()
    money = desk(db, "money")
    assert [i.title for i in money] == ["Check invoice I-2", "Invoice I-1 is USD 250 too high"]
    assert money[1].amount == 250.0
    vendor = desk(db, "decide")
    assert [i.title for i in vendor] == ["Gulf Line: insurance expired 1 day ago"]
    assert vendor[0].detail == f"Insurance expired {shipments.day(days(-1))}"  # "19 Dec", not "19 dec"


def test_order_and_cap(db):
    for i in range(70):
        thread(db, subject=f"T{i}", reply_due_at=utcnow() - timedelta(hours=i + 1))
    ops.quote(db, stage="new", due_at=at(0.5))
    items = desk(db)
    assert len(items) == insights.MAX_ITEMS
    assert items[0].detail.startswith("T69") and items[1].detail.startswith("T68")
    rank = [insights.SEVERITY[i.severity] for i in items]
    assert rank == sorted(rank)


def test_handled_shows_agents_from_the_last_day(client, db):
    record(db, "workspace", 0, "queued", "Reminded Gulf Line", Actor.agent("rate_chaser"))
    record(db, "workspace", 0, "settings", "By a person", Actor("user", "Mia"))
    record(db, "workspace", 0, "queued", "Long ago", Actor.agent("rate_chaser")).created_at = at(-2)
    db.commit()
    assert [e["text"] for e in client.get("/api/v1/desk").json()["handled"]] == ["Reminded Gulf Line"]


def test_a_suspicious_email_is_never_an_ordinary_reply(db):
    real = ops.partner(db, "Gulf Line")
    q = ops.quote(db, stage="new")
    thread(db, subject="Late", reply_due_at=utcnow() - timedelta(days=9))
    fake = {"contact_name": "Farah Siddiqui", "contact_email": "accounts@gulf1ine.example", "partner_id": real.id}
    warnings = [
        {"kind": "lookalike_domain", "message": "gulf1ine.example looks like gulfline.example"},
        {"kind": "bank_change", "message": "Asks to change bank details"},
    ]
    late = thread(db, **fake, warnings=warnings, category="rate_reply", quote_id=q.id)
    thread(db, **fake, warnings=warnings, state="spam")
    items = desk(db)
    first = items[0]
    assert first.title == "Check a suspicious email from accounts@gulf1ine.example"
    assert (first.detail, first.action, first.href) == (warnings[0]["message"], "Check", f"/inbox/{late.id}")
    assert "Farah" not in first.model_dump_json() and "Gulf Line" not in first.model_dump_json()
    assert [i.action for i in items] == ["Check", "Reply", "Ask the customer"]
    assert "reply was due" not in items[2].detail

    # It does not have to be late, or need a reply, to be dangerous.
    late.needs_reply, late.reply_due_at = False, None
    db.commit()
    assert (desk(db)[0].action, desk(db)[0].due_at) == ("Check", None)


def test_one_draft_is_handled_once(client, db):
    chaser = Actor.agent("rate_chaser")
    for outbox_id in (7, 8):
        for kind in ("thread", "quote", "shipment"):
            record(db, kind, 1, "drafted", f"Drafted: mail {outbox_id}", chaser, outbox_id=outbox_id)
    record(db, "thread", 1, "sorted", "Sorted a mail", chaser)
    record(db, "thread", 2, "sorted", "Sorted a mail", chaser)
    db.commit()
    handled = [e["text"] for e in client.get("/api/v1/desk").json()["handled"]]
    assert handled == ["Sorted a mail", "Sorted a mail", "Drafted: mail 8", "Drafted: mail 7"]


# --- Report ----------------------------------------------------------------------------------------


def test_report_by_hand(client, db):
    ops.save_company(db, base_currency="USD", exchange_rates={"AED": 0.25})
    a, b = ops.customer(db), ops.customer(db, "Beta", "b@beta.example")

    def q(ref, age, hours=None, **kw):
        created = at(-age)
        sent = created + timedelta(hours=hours) if hours is not None else None
        decided = at(-1) if kw.get("stage") in ("won", "lost") else None
        ops.quote(db, ref, created_at=created, sent_at=sent, decided_at=decided, **kw)

    q("Q-1", 3, 2, stage="won", sell_total=1000.0, cost_total=800.0, customer_id=a.id)
    q("Q-2", 4, 4, stage="won", sell_total=4000.0, cost_total=2000.0, sell_currency="AED", customer_id=a.id)
    q("Q-3", 5, 12, stage="won", sell_total=500.0, cost_total=None, customer_id=b.id)  # cost unknown
    q("Q-4", 6, 6, stage="won", sell_total=9e6, cost_total=1.0, sell_currency="JPY", customer_id=b.id)  # no rate
    q("Q-5", 7, 24, stage="lost", lost_reason="Too expensive")
    q("Q-6", 8, None, stage="lost")
    q("Q-7", 2, None, stage="new")
    q("Q-8", 400, 1, stage="quoted")  # before the period

    who = ops.partner(db)
    ops.bill(db, who, [("Ocean freight", 2050)], shipment=ops.job(db, who))
    ops.bill(db, who, [("Freight", 400), ("Extra", 100)], "INV-2", "AED", shipment=ops.job(db, who))
    ops.shipment(db, free_days=2, free_time_from=days(-4), demurrage_per_day=100.0, currency="AED")
    ops.shipment(db, free_days=2, free_time_from=days(-300), free_time_stopped_on=days(-200), demurrage_per_day=9.0)
    db.add_all([m.AICall(operation="triage", model="x", cost_usd=0.01), m.AICall(operation="triage", model="x")])
    thread(db)
    db.commit()

    r = client.get("/api/v1/reports", params={"days": 30}).json()
    assert (r["requests"], r["quoted"], r["won"], r["lost"], r["win_rate_pct"]) == (7, 5, 4, 2, 66.7)
    assert r["median_quote_hours"] == 6  # 2 4 6 12 24
    assert (r["revenue"], r["cost"], r["margin"], r["margin_pct"]) == (2500, 1300, 700, 35)
    assert r["overcharges_found"] == 225  # 200 USD and 100 AED
    assert r["demurrage_exposure"] == 75  # 3 days at 100 AED
    assert r["top_customers"] == [
        {"name": "Al Noor Trading", "value": 2000, "count": 2},
        {"name": "Beta", "value": 500, "count": 1},
    ]
    assert r["top_lanes"] == [{"name": "Shanghai to Jeddah", "value": 2500, "count": 3}]
    assert {x["name"]: x["count"] for x in r["lost_reasons"]} == {"Too expensive": 1, "No reason given": 1}
    assert (r["ai_calls"], r["ai_cost_usd"], r["ai_by_operation"][0]["count"]) == (2, 0.01, 2)
    assert r["mail_by_category"] == [{"name": "status_check", "value": 1, "count": 1}]
    for name in ("requests", "quoted", "won"):
        assert sum(w[name] for w in r["weekly"]) == r[name]


def test_weeks_without_anything_are_there(client):
    r = client.get("/api/v1/reports", params={"days": 90}).json()
    assert len(r["weekly"]) in (13, 14) and all(w["requests"] == 0 for w in r["weekly"])
    assert (r["win_rate_pct"], r["median_quote_hours"], r["margin_pct"]) == (None, None, None)
    assert client.get("/api/v1/reports", params={"days": 3}).status_code == 422


# --- Search ---------------------------------------------------------------------------------------------


def test_search(client, db):
    buyer = ops.customer(db)
    who = ops.partner(db, "Noor Transport")
    row = ops.shipment(db, customer=buyer, container_no="CSQU3054383", bl_no="MAEU1234")
    q = ops.quote(db, ref="Q-1001", customer_id=buyer.id)
    ops.quote(db, ref="Q-10010")
    ops.bill(db, who, [("Freight", 1)], "NOOR-5")
    mail = thread(db, subject="Al Noor asks about Q-1001")

    def search(text, **kw):
        return client.get("/api/v1/search", params={"q": text, **kw}).json()

    hits = search("q-1001")
    assert hits[0]["href"] == f"/quotes/{q.id}" and hits[1]["title"] == "Q-10010"
    assert f"/inbox/{mail.id}" in {h["href"] for h in hits}
    assert (
        [h["href"] for h in search("csqu 305438-3")]
        == [f"/shipments/{row.id}"]
        == [h["href"] for h in search("MAEU1234")]
    )
    everything = {"quote", "shipment", "partner", "customer", "invoice", "thread"}
    assert {h["type"] for h in search("noor")} == everything
    assert next(h for h in search("noor") if h["type"] == "partner")["href"] == f"/vendors/{who.id}"
    assert search("%%") == [] and search("__") == []
    assert client.get("/api/v1/search", params={"q": "x"}).status_code == 422


def test_many_emails_do_not_hide_the_vendor(client, db):
    for i in range(30):
        thread(db, subject=f"Gulf {i}")
    ops.partner(db, "Gulf Line")
    hits = client.get("/api/v1/search", params={"q": "gulf", "limit": 5}).json()
    assert len(hits) == 5 and "partner" in {h["type"] for h in hits}


@pytest.mark.parametrize("path", ["/desk", "/reports", "/search?q=ab"])
def test_a_login_is_needed_and_a_viewer_may_read(db, path):
    viewer = make_user(db, "viewer", "v@example.com")
    headers = {"Authorization": f"Bearer {security.issue_token(db, viewer, 1)}"}
    assert TestClient(app, headers=headers).get(f"/api/v1{path}").status_code == 200
    assert TestClient(app).get(f"/api/v1{path}").status_code == 401


def test_the_desk_follows_the_role(client, db):
    ops.quote(db)
    who = ops.partner(db)
    job = ops.job(db, who)
    bill = ops.bill(db, who, [("Ocean freight", 1850.0)], shipment=job, due_on=days(1))
    outbox.queue(
        db,
        author="invoice_auditor",
        kind="invoice_dispute",
        title="Query it",
        to=["a@b.example"],
        subject="s",
        body="b",
    )
    outbox.queue(
        db, author="rate_buyer", kind="rate_request", title="Ask for rates", to=["a@b.example"], subject="s", body="b"
    )
    db.commit()
    seen = {}
    for role in ("operator", "accounts", "sales", "operations", "viewer"):
        person = sign_in(db, make_user(db, role, f"{role}@example.com"))
        out = person.get("/api/v1/desk").json()
        assert person.get("/api/v1/me").json()["pending_approvals"] == out["pending_approvals"]
        seen[role] = ({i["key"].split("-")[0] for i in out["items"]}, out["pending_approvals"])
    assert seen["operator"] == seen["viewer"] == ({"quote", "invoice", "approvals"}, 2)
    assert seen["accounts"] == ({"invoice", "approvals"}, 1)
    assert seen["sales"] == ({"quote", "approvals"}, 1)
    assert seen["operations"] == (set(), 0)
    assert bill.status == "received"
