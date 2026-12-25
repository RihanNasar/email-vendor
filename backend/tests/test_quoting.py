"""The agents that ask vendors and build prices."""

from datetime import timedelta

import pytest

from app.automation import quoting
from app.core.config import settings
from app.core.db import utcnow
from app.domain import models as m
from app.mail import sender
from app.services import quotes
from app.services.money import sell_lines
from tests.test_agents import ago, drafts, run

API = "/api/v1"


@pytest.fixture
def vendors(db):
    rows = [
        m.Partner(company="Gulf Line", email="rates@gulf.example", kind="carrier", modes=["sea"],
                  lanes=[{"origin": "Shanghai", "destination": "Jeddah"}], preferred=True),
        m.Partner(company="Orient Sea", email="sales@orient.example", kind="forwarder", modes=["sea"]),
        m.Partner(company="Sky Cargo", email="ops@sky.example", kind="carrier", modes=["air"]),
        m.Partner(company="Port Brokers", email="desk@port.example", kind="customs_broker"),
        m.Partner(company="Old Line", email="old@line.example", kind="carrier", modes=["sea"], active=False),
        m.Partner(company="Lapsed Line", email="x@lapsed.example", kind="carrier", modes=["sea"], insurance_expires_on=ago(days=3).date()),
    ]  # fmt: skip
    db.add_all(rows)
    db.commit()
    return {p.company: p for p in rows}


@pytest.fixture
def quote(db, vendors):
    row = m.Quote(
        ref="Q-1001", kind="freight", stage="new", origin="Shanghai", destination="Jeddah", mode="sea", equipment="1x40HC",
        commodity="Tiles", packages=20, weight_kg=9000, volume_cbm=40, ready_on=(utcnow() + timedelta(days=9)).date(),
        incoterm="FOB", contact_name="Sara", contact_email="sara@acme.example",
        field_meta={"weight_kg": {"source": "email", "verified": False}},
    )  # fmt: skip
    db.add(row)
    db.flush()
    row.updated_at = ago(minutes=5)
    db.commit()
    assert quotes.missing_fields(row) == []
    return row


def offer(db, quote, partner, total, **kw):
    row = m.Offer(quote_id=quote.id, partner_id=partner.id, currency="USD", total=total, source="portal",
                  lines=[{"label": "Ocean freight", "amount": total - 100}, {"label": "Documentation", "amount": 100}], **kw)  # fmt: skip
    db.add(row)
    for r in quote.rate_requests:
        if r.partner_id == partner.id:
            r.status = "answered"
    db.commit()
    return row


def test_picks_the_vendors_that_fit_and_waits_for_approval(client, db, quote, vendors, monkeypatch):
    monkeypatch.setattr(settings, "mail_transport", "console")
    run(db)
    run(db)
    asked = drafts(db, "rate_buyer")
    assert {d.to_emails[0] for d in asked} == {"rates@gulf.example", "sales@orient.example"}
    assert all(d.status == "pending" and d.kind == "rate_request" for d in asked)
    assert "Runs Shanghai to Jeddah" in next(d.reason for d in asked if "Gulf" in d.title)
    assert "1 details were read" in asked[0].reason
    assert "acme" not in (asked[0].subject + asked[0].body).lower()  # vendors never learn who the customer is
    db.refresh(quote)
    assert quote.stage == "new"
    out = client.get(f"{API}/quotes/{quote.id}").json()
    assert len(out["drafts"]) == 2 and all(r["needs_approval"] for r in out["rate_requests"])
    # A vendor's own page does not show what nobody has approved.
    token = vendors["Gulf Line"].portal_token
    assert quote.ref not in client.get(f"{API}/public/hub/{token}").text
    # Really sent: now they count as asked.
    client.post(f"{API}/outbox/{asked[0].id}/approve")
    db.expire_all()
    asked[0].send_at = ago(seconds=1)
    db.commit()
    assert sender.deliver_due(db) == 1
    db.expire_all()
    assert quote.stage == "sourcing"


def test_throwing_the_drafts_away_is_an_answer(client, db, quote, vendors):
    run(db)
    ids = [d.id for d in drafts(db, "rate_buyer")]
    client.post(f"{API}/outbox/dismiss", json={"ids": ids})
    db.expire_all()
    run(db)
    assert len(drafts(db, "rate_buyer")) == len(ids)
    # and a person can still ask the same vendor
    r = client.post(f"{API}/quotes/{quote.id}/request-rates", json={"partner_ids": [vendors["Gulf Line"].id]})
    assert r.status_code == 200, r.text


@pytest.mark.parametrize(
    "change",
    [
        lambda q: setattr(q, "origin", None),
        lambda q: setattr(q, "created_at", ago(days=30)),
        lambda q: setattr(q, "updated_at", utcnow()),
        lambda q: setattr(q, "thread", m.Thread(subject="x", warnings=[{"kind": "lookalike_domain", "message": "!"}])),
    ],
)
def test_when_vendors_are_not_asked(db, quote, change):
    change(quote)
    db.commit()
    if change.__code__.co_consts[1] != "updated_at":
        quote.updated_at = ago(minutes=5)
        db.commit()
    quoting.rate_buyer(db)
    assert drafts(db, "rate_buyer") == []


def test_nobody_fits(db, quote, vendors):
    for name in ("Gulf Line", "Orient Sea"):
        vendors[name].active = False
    db.commit()
    run(db)
    run(db)
    assert drafts(db, "rate_buyer") == []
    said = [e.text for e in db.query(m.Event).filter_by(entity_type="quote", entity_id=quote.id)]
    assert len(said) == 1 and said[0].startswith("No vendor on file clearly fits")


def test_builds_a_price_once_the_offers_are_in(client, db, quote, vendors):
    run(db)
    offer(db, quote, vendors["Orient Sea"], 2000)
    run(db)
    assert drafts(db, "price_builder") == []  # Gulf Line may still answer
    offer(db, quote, vendors["Gulf Line"], 1800, valid_until=(utcnow() + timedelta(days=2)).date())
    run(db)
    run(db)
    (draft,) = drafts(db, "price_builder")
    assert draft.kind == "quote" and draft.status == "pending" and draft.to_emails == ["sara@acme.example"]
    assert "Gulf Line, from 2 offers" in draft.reason and "15%" in draft.reason and "USD 270" in draft.reason
    assert "Gulf" not in draft.body and "2,070" in draft.body  # the customer sees our price and never the vendor
    db.refresh(quote)
    assert (quote.sell_total, quote.cost_total, quote.stage) == (2070, 1800, "new")
    assert quote.valid_until == (utcnow() + timedelta(days=2)).date()  # never longer than the vendor's own offer

    # A better offer before anyone sent it: the old draft goes, a new one takes its place.
    offer(db, quote, vendors["Sky Cargo"], 1500)
    run(db)
    old, new = drafts(db, "price_builder")
    assert (old.status, new.status) == ("dismissed", "pending") and "1,725" in new.body
    # Thrown away by a person: that is final.
    client.post(f"{API}/outbox/{new.id}/dismiss")
    db.expire_all()
    run(db)
    assert len(drafts(db, "price_builder")) == 2


def test_a_price_somebody_set_is_left_alone(client, db, quote, vendors):
    row = offer(db, quote, vendors["Gulf Line"], 1800)
    body = {"offer_id": row.id, "currency": "USD", "lines": [{"label": "All in", "amount": 2500}]}
    assert client.put(f"{API}/quotes/{quote.id}/price", json=body).status_code == 200
    db.expire_all()
    run(db)
    db.refresh(quote)
    assert drafts(db, "price_builder") == [] and quote.sell_total == 2500


def test_offers_read_from_email_are_checked_by_a_person_first(db, quote, vendors):
    row = offer(db, quote, vendors["Gulf Line"], 1800, needs_review=True)
    run(db)
    assert drafts(db, "price_builder") == []
    row.needs_review = False
    db.commit()
    run(db)
    assert len(drafts(db, "price_builder")) == 1


def test_an_approved_price_that_went_stale_does_not_leave(client, db, quote, vendors):
    row = offer(db, quote, vendors["Gulf Line"], 1800)
    run(db)
    (draft,) = drafts(db, "price_builder")
    client.post(f"{API}/outbox/{draft.id}/approve")
    db.expire_all()
    row.total, draft.send_at = 2200, ago(seconds=1)
    db.commit()
    sender.deliver_due(db)
    db.expire_all()
    assert draft.status == "dismissed" and "changed" in draft.error


def test_neither_can_be_set_to_send_by_itself(client):
    for key in ("rate_buyer", "price_builder"):
        assert client.patch(f"{API}/agents/{key}", json={"mode": "auto"}).status_code == 400


@pytest.mark.parametrize("cost, markup", [(1234.56, 15), (99.99, 0), (10, 33.3), (0.03, 7)])
def test_lines_always_add_up(cost, markup):
    lines = sell_lines(
        [{"label": "a", "amount": 333.33}, {"label": "b", "amount": 0}, {"label": "c", "amount": 66.67}], cost, markup
    )
    assert round(sum(x["amount"] for x in lines), 2) == round(cost * (1 + markup / 100) + 1e-9, 2)
