import re
import sys
import threading
from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import app.ai
from app.core import security, tenancy
from app.core.db import SessionLocal, engine, utcnow
from app.domain import settings_store
from app.domain.events import Actor
from app.domain.models import Event, Message, OutboxItem, Quote, RateRequest, Shipment, Thread, User
from app.main import app as fastapi_app
from app.services import quotes
from tests.conftest import make_user
from tests.quote_factories import (
    API,
    FREIGHT,
    ask,
    days,
    deliver,
    load,
    mail,
    new_partner,
    new_quote,
    offer,
    price,
    sent_quote,
)

AGENT = Actor.agent("intake")


def outcome(client, quote, value, **extra):
    return client.post(f"{API}/quotes/{quote['id']}/outcome", json={"outcome": value, **extra})


def tags(out: dict) -> dict[str, list[str]]:
    return {o["partner"]["company"]: o["tags"] for o in out["offers"]}


# --- The whole way ------------------------------------------------------------------------


def test_from_request_to_shipment(client, db):
    quote = new_quote(client)
    assert (quote["stage"], quote["missing"], quote["ref"]) == ("new", [], "Q-1001")
    assert quote["customer"]["name"] == "Al Noor Trading"
    gulf, red = new_partner(db, "Gulf Line"), new_partner(db, "Red Sea Shipping")

    out = ask(client, quote, gulf, red)
    assert (out["stage"], out["asked_count"]) == ("sourcing", 2)
    assert [r["status"] for r in out["rate_requests"]] == ["queued", "queued"]
    assert len(deliver(db, "rate_request")) == 2
    request = db.scalar(select(RateRequest).where(RateRequest.partner_id == gulf.id))
    assert request.status == "sent" and request.sent_at and request.message_ref.endswith("@test>")

    offer(client, quote, gulf, 2450, transit_days=21)
    out = offer(client, quote, red, 2646, transit_days=30)
    assert (out["offer_count"], out["best_offer"]) == (2, 2450)
    chosen = next(o for o in out["offers"] if o["partner"]["id"] == gulf.id)

    out = price(client, quote, 2817.5, chosen["id"]).json()
    assert (out["cost_total"], out["sell_total"], out["selected_offer_id"]) == (2450, 2817.5, chosen["id"])
    assert out["valid_until"] == days(14).isoformat()
    assert out["stage"] == "sourcing"

    assert client.post(f"{API}/quotes/{quote['id']}/send", json={}).status_code == 200
    (email,) = deliver(db, "quote")
    assert email.to_emails == ["omar@al-noor-trading.com"]
    assert "USD 2,817.50" in email.body and out["customer_url"] in email.body and "[Q-1001]" in email.subject
    for secret in ("2,450", "2450", "Gulf Line", "Red Sea"):
        assert secret not in email.subject + email.body
    out = client.get(f"{API}/quotes/{quote['id']}").json()
    assert out["stage"] == "quoted" and out["sent_at"].endswith("Z")

    out = outcome(client, quote, "won").json()
    assert out["stage"] == "won" and out["shipment_id"]
    shipment = db.get(Shipment, out["shipment_id"])
    assert (shipment.partner_id, shipment.cost_total, shipment.sell_total) == (gulf.id, 2450, 2817.5)
    db.expire_all()
    results = {r.partner_id: (r.status, r.outcome) for r in db.scalars(select(RateRequest))}
    assert results == {gulf.id: ("closed", "won"), red.id: ("closed", "lost")}

    notices = {i.partner_id: i for i in mail(db, "outcome_notice")}
    assert {i.status for i in notices.values()} == {"scheduled"}
    assert "USD 2,450" in notices[gulf.id].body
    assert "about 8% above the rate we chose" in notices[red.id].body
    assert "9 days longer" in notices[red.id].body
    for secret in ("Gulf", "2,450", "2450", "2,817"):
        assert secret not in notices[red.id].body + notices[red.id].subject


# --- Missing fields and where values come from ------------------------------------------------


def test_missing_fields_depend_on_the_kind(client):
    empty = client.post(f"{API}/quotes", json={}).json()
    assert empty["missing"] == ["origin", "destination", "mode", "commodity", "weight_kg", "ready_on"]
    customs = client.post(f"{API}/quotes", json={"kind": "customs", "destination": "Jeddah"}).json()
    assert customs["missing"] == ["commodity", "hs_code", "cargo_value"]
    supply = client.post(f"{API}/quotes", json={"kind": "supply", "items": [{"description": "  "}]}).json()
    assert supply["missing"] == ["items", "destination"]
    items = [{"description": "Pallet jack", "quantity": 4, "unit": "pcs"}]
    supply = client.patch(f"{API}/quotes/{supply['id']}", json={"items": items, "destination": "Riyadh"}).json()
    assert supply["missing"] == [] and supply["items"][0]["quantity"] == 4


def make(db, **fields) -> Quote:
    meta = {f: {"source": "email", "confidence": 0.6} for f in fields}
    quote = quotes.create_quote(db, fields=fields, meta=meta, actor=AGENT)
    db.commit()
    return quote


def test_reading_more_mail_never_overwrites_a_checked_value(client, db):
    quote = make(db, weight_kg=12000, origin="Shanghai", mode="sea")
    r = client.patch(f"{API}/quotes/{quote.id}", json={"weight_kg": 11500})
    assert r.json()["field_meta"]["weight_kg"] == {
        "source": "user",
        "verified": True,
        "confidence": None,
        "evidence": None,
    }
    assert r.json()["field_meta"]["origin"]["verified"] is False
    quote = quotes.get(db, quote.id)
    read = {"weight_kg": 99999, "origin": "Ningbo", "mode": "air", "commodity": "Tiles", "hs_code": None, "junk": 1}
    meta = {
        "origin": {"source": "email", "confidence": 0.9, "evidence": "from Ningbo"},
        "mode": {"source": "email", "confidence": 0.2},
        "commodity": {"source": "document"},
    }
    assert quotes.merge_fields(db, quote, read, meta, AGENT) == ["origin", "commodity"]
    assert (quote.weight_kg, quote.origin, quote.mode, quote.commodity) == (11500, "Ningbo", "sea", "Tiles")
    assert quote.field_meta["origin"]["evidence"] == "from Ningbo"


def test_after_the_price_is_out_reading_only_fills_gaps(client, db):
    out, _ = sent_quote(client, db)
    quote = load(db, out)
    quote.field_meta = {f: {**m, "verified": False} for f, m in quote.field_meta.items()}
    db.commit()
    sure = {"source": "email", "confidence": 1}
    changed = quotes.merge_fields(
        db, quote, {"origin": "Ningbo", "hs_code": "6907"}, {"origin": sure, "hs_code": sure}, AGENT
    )
    assert changed == ["hs_code"] and quote.origin == "Shanghai"


def test_bad_values_from_a_reading_are_dropped_not_fatal(db):
    quote = make(db, mode="teleport", weight_kg=-5, ready_on="soon", origin="x" * 900, commodity="Tiles\x00")
    assert (quote.mode, quote.weight_kg, quote.ready_on) == (None, None, None)
    assert len(quote.origin) == 255 and quote.commodity == "Tiles"


def test_confirm(client, db):
    quote = make(db, weight_kg=12000, origin="Shanghai")
    url = f"{API}/quotes/{quote.id}/confirm"
    out = client.post(url, json={"fields": ["origin"]}).json()
    assert out["field_meta"]["origin"]["verified"] and not out["field_meta"]["weight_kg"]["verified"]
    assert out["field_meta"]["origin"]["source"] == "email"
    assert client.post(url, json={}).json()["field_meta"]["weight_kg"]["verified"]
    assert client.post(url, json={"fields": ["password"]}).status_code == 400


def test_clearing_a_field_makes_it_missing_again(client):
    quote = new_quote(client)
    out = client.patch(f"{API}/quotes/{quote['id']}", json={"weight_kg": None}).json()
    assert out["missing"] == ["weight_kg"] and "weight_kg" not in out["field_meta"]


def test_links_in_the_body_are_checked(client, db):
    quote = new_quote(client)
    for body in ({"customer_id": 999}, {"owner_id": 999}):
        assert client.patch(f"{API}/quotes/{quote['id']}", json=body).status_code == 400
    assert client.post(f"{API}/quotes", json={"customer_id": 999}).status_code == 400
    assert client.post(f"{API}/quotes", json={"origin": "x" * 300}).status_code == 400
    assert client.get(f"{API}/quotes/999").status_code == 404
    other = new_quote(client)
    out = offer(client, other, new_partner(db), 100)
    assert client.delete(f"{API}/quotes/{quote['id']}/offers/{out['offers'][0]['id']}").status_code == 404
    assert price(client, quote, 100, out["offers"][0]["id"]).status_code == 400


def test_create_links_the_conversation_and_its_customer(db):
    thread = Thread(subject="Need a rate")
    db.add(thread)
    db.commit()
    quote = quotes.create_quote(
        db, fields=FREIGHT, meta={}, contact_email="A@Acme.com", contact_name="Ann", thread=thread, actor=AGENT
    )
    assert thread.quote_id == quote.id and thread.customer_id == quote.customer_id
    assert quote.contact_email == "a@acme.com"
    assert not any(m["verified"] for m in quote.field_meta.values())


def test_from_pasted_text(client, monkeypatch):
    found = SimpleNamespace(
        kind="freight", fields={"origin": "Shanghai", "weight_kg": 500}, meta={"origin": {"confidence": 0.9}}, items=[]
    )
    fake = SimpleNamespace(read_request=lambda db, text, **_: found)
    monkeypatch.setitem(sys.modules, "app.ai.extract", fake)
    monkeypatch.setattr(app.ai, "extract", fake, raising=False)
    out = client.post(f"{API}/quotes/from-text", json={"text": "500 kg from Shanghai pls"}).json()
    assert out["origin"] == "Shanghai"
    assert not out["field_meta"]["origin"]["verified"] and not out["field_meta"]["weight_kg"]["verified"]
    events = client.get(f"{API}/quotes/{out['id']}/events").json()
    assert any("500 kg from Shanghai pls" in e["text"] for e in events)


def test_ask_missing_waits_for_a_person_and_does_not_pile_up(db, owner):
    quote = quotes.create_quote(
        db, fields={"origin": "Shanghai"}, meta={}, contact_email="ann@acme.com", contact_name="Ann", actor=AGENT
    )
    item = quotes.ask_missing(db, quote, owner)
    assert (item.status, item.kind, item.send_at) == ("pending", "missing_info", None)
    assert "total weight" in item.body and "Where should we collect" not in item.body
    assert quotes.ask_missing(db, quote, owner).id == item.id
    complete = quotes.create_quote(db, fields=FREIGHT, meta={}, contact_email="ann@acme.com", actor=AGENT)
    with pytest.raises(HTTPException) as error:
        quotes.ask_missing(db, complete, owner)
    assert error.value.status_code == 409


def test_ask_missing_returns_the_draft(client):
    quote = new_quote(client, weight_kg=None)
    draft = client.post(f"{API}/quotes/{quote['id']}/ask-missing").json()
    assert (draft["status"], draft["kind"], draft["quote"]["ref"]) == ("pending", "missing_info", "Q-1001")
    assert draft["to_emails"] == ["omar@al-noor-trading.com"]


# --- Asking vendors -----------------------------------------------------------------------------


def test_rate_request_emails_keep_the_customer_private(client, db):
    quote = new_quote(
        client,
        commodity="Al Noor Trading ceramic tiles",
        pickup_address="Unit 7, Pudong",
        delivery_address="Al Noor warehouse, Industrial City",
        cargo_value=55555,
        cargo_currency="USD",
        special_instructions="Call Omar on +966 50 123 4567 or omar@al-noor-trading.com, see www.al-noor-trading.com/x",
    )
    gulf, red = new_partner(db, "Gulf Line", contact_name="Lena"), new_partner(db, "Red Sea Shipping")
    price(client, quote, 7777)
    ask(client, quote, gulf, red, note="For Omar Hassan at AL NOOR TRADING. Need it fast.")
    items = mail(db, "rate_request")
    assert [i.to_emails for i in items] == [[gulf.email], [red.email]]
    for item, other in zip(items, (red, gulf), strict=True):
        # The key in the link is random, and now and then spells a name.
        text = re.sub(r"https?://\S+", "", f"{item.subject}\n{item.body}").lower()
        assert item.cc_emails == item.bcc_emails == [] and item.thread_id is None
        assert "[q-1001]" in item.subject.lower() and "/p/rate/" in item.body and "just reply" in item.body
        for secret in ("omar", "hassan", "noor", "4567", "7,777", "7777", "55,555", "pudong", "industrial city"):
            assert secret not in text, secret
        assert other.company.lower() not in text and other.email not in text
        assert "ceramic tiles" in text and "12,000 kg" in text and "need it fast" in text
    assert "Hello Lena," in items[0].body


def test_request_rates_rules(client, db):
    quote = new_quote(client)
    ok = new_partner(db, "Good")
    off = new_partner(db, "Dormant", active=False)
    uninsured = new_partner(db, "Risky", insurance_expires_on=days(-1))
    unlicensed = new_partner(db, "Lapsed", license_expires_on=days(-3))
    url = f"{API}/quotes/{quote['id']}/request-rates"
    for partner, words in ((off, "Dormant"), (uninsured, "insurance"), (unlicensed, "licence")):
        r = client.post(url, json={"partner_ids": [ok.id, partner.id]})
        assert r.status_code == 400 and words in r.json()["detail"] and partner.company in r.json()["detail"]
    assert client.post(url, json={"partner_ids": [999]}).status_code == 400
    past = (utcnow() - timedelta(hours=1)).isoformat()
    assert client.post(url, json={"partner_ids": [ok.id], "respond_by": past}).status_code == 400
    assert mail(db, "rate_request") == []

    out = ask(client, quote, ok)
    hours = (load(db, quote).rate_requests[0].respond_by - utcnow()).total_seconds() / 3600
    assert 23.9 < hours <= 24
    assert ask(client, quote, ok)["asked_count"] == out["asked_count"] == 1
    assert len(mail(db, "rate_request")) == 1


def test_someone_whose_request_was_stopped_can_be_asked_again(client, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    (item,) = mail(db, "rate_request")
    item.status = "dismissed"
    db.commit()
    ask(client, quote, partner)
    assert [i.status for i in mail(db, "rate_request")] == ["dismissed", "scheduled"]
    assert len(load(db, quote).rate_requests) == 1


def test_freight_needs_a_route_before_vendors_are_asked(client, db):
    quote = new_quote(client, origin=None, origin_country=None)
    r = client.post(f"{API}/quotes/{quote['id']}/request-rates", json={"partner_ids": [new_partner(db).id]})
    assert r.status_code == 409


def test_reminders(client, db):
    quote, partner = new_quote(client), new_partner(db)
    request = ask(client, quote, partner)["rate_requests"][0]
    url = f"{API}/quotes/{quote['id']}/rate-requests/{request['id']}/remind"
    assert client.post(url).status_code == 409  # the first email is still here
    deliver(db, "rate_request")
    assert client.post(url).status_code == 200
    assert client.post(url).status_code == 200
    (item,) = deliver(db, "rate_reminder")
    assert "Omar" not in item.body and "Noor" not in item.body
    out = client.get(f"{API}/quotes/{quote['id']}").json()
    assert out["rate_requests"][0]["reminder_count"] == 1
    client.post(url)
    offer(client, quote, partner, 100)
    assert [i.status for i in mail(db, "rate_reminder")] == ["sent", "dismissed"]
    assert client.post(url).status_code == 409


# --- Offers -------------------------------------------------------------------------------------------


def test_a_new_offer_replaces_the_last_and_clears_the_choice(client, db):
    quote, partner = new_quote(client), new_partner(db)
    out = offer(client, quote, partner, 2450)
    price(client, quote, 3000, out["offers"][0]["id"])
    out = offer(client, quote, partner, 2600)
    assert [o["total"] for o in out["offers"]] == [2600]
    assert out["selected_offer_id"] is None and out["cost_total"] is None and out["sell_total"] == 3000
    changed = db.scalar(select(Event).where(Event.verb == "offer_changed", Event.entity_type == "quote"))
    assert (changed.data["previous_total"], changed.data["total"]) == (2450, 2600)
    assert "USD 2,450" in changed.text and "USD 2,600" in changed.text
    assert db.scalar(select(func.count(Event.id)).where(Event.verb == "selection_cleared")) == 1
    r = client.post(f"{API}/quotes/{quote['id']}/send", json={})
    assert r.status_code == 409 and "changed" in r.json()["detail"]
    price(client, quote, 3000, out["offers"][0]["id"])
    assert client.post(f"{API}/quotes/{quote['id']}/send", json={}).status_code == 200


def test_editing_the_chosen_offer_blocks_sending_until_repriced(client, db):
    quote, partner = new_quote(client), new_partner(db)
    offer_id = offer(client, quote, partner, 2450)["offers"][0]["id"]
    price(client, quote, 3000, offer_id)
    url = f"{API}/quotes/{quote['id']}/offers/{offer_id}"
    out = client.patch(url, json={"lines": [{"label": "All in", "amount": 2900}]}).json()
    assert out["offers"][0]["total"] == 2900
    assert client.post(f"{API}/quotes/{quote['id']}/send", json={}).status_code == 409
    assert price(client, quote, 3000, offer_id).json()["cost_total"] == 2900
    assert client.post(f"{API}/quotes/{quote['id']}/send", json={}).status_code == 200


def test_offer_total_must_be_positive(client, db):
    quote, partner = new_quote(client), new_partner(db)
    body = {"partner_id": partner.id, "currency": "USD"}
    lines = [{"label": "Freight", "amount": 100}, {"label": "Discount", "amount": -100}]
    r = client.post(f"{API}/quotes/{quote['id']}/offers", json={**body, "lines": lines})
    assert r.status_code == 400
    lines[1]["amount"] = -0.1
    r = client.post(f"{API}/quotes/{quote['id']}/offers", json={**body, "lines": lines})
    assert r.json()["offers"][0]["total"] == 99.9


def from_email(db, quote, partner, total, **extra):
    result = quotes.record_offer(
        db,
        load(db, quote),
        partner,
        currency="USD",
        lines=[{"label": "Freight", "amount": total}],
        source="email",
        needs_review=True,
        evidence=f"USD {total}",
        actor=Actor.agent("triage"),
        **extra,
    )
    db.commit()
    return result


def test_an_offer_read_from_email_must_be_checked_before_the_price_goes_out(client, db):
    quote, partner = new_quote(client), new_partner(db)
    message = Message(thread=Thread(subject="Re"), direction="in", from_email=partner.email)
    db.add(message)
    db.commit()
    read = from_email(db, quote, partner, 2450, message=message)
    out = price(client, quote, 3000, read.id).json()
    assert out["offers"][0]["needs_review"] and out["offers"][0]["message_id"] == message.id
    r = client.post(f"{API}/quotes/{quote['id']}/send", json={})
    assert r.status_code == 409 and "Check it" in r.json()["detail"]
    assert client.patch(f"{API}/quotes/{quote['id']}/offers/{read.id}", json={}).json()["offers"][0]["evidence"]
    assert client.post(f"{API}/quotes/{quote['id']}/send", json={}).status_code == 200


def test_an_email_repeating_a_known_price_does_not_undo_the_check(client, db):
    quote, partner = new_quote(client), new_partner(db)
    known = offer(client, quote, partner, 2450)["offers"][0]["id"]
    assert from_email(db, quote, partner, 2450).id == known
    assert from_email(db, quote, partner, 2500).id != known


def test_removing_an_offer_puts_the_vendor_back_to_waiting(client, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    deliver(db, "rate_request")
    out = offer(client, quote, partner, 2450)
    assert out["rate_requests"][0]["status"] == "answered"
    price(client, quote, 3000, out["offers"][0]["id"])
    out = client.delete(f"{API}/quotes/{quote['id']}/offers/{out['offers'][0]['id']}").json()
    assert (out["offers"], out["selected_offer_id"], out["rate_requests"][0]["status"]) == ([], None, "sent")


def test_an_agent_reading_a_decline_does_not_delete_a_price(client, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    offer(client, quote, partner, 2450)
    request = load(db, quote).rate_requests[0]
    quotes.record_decline(db, request, "no space", Actor.agent("triage"))
    db.commit()
    assert load(db, quote).rate_requests[0].status == "answered" and len(load(db, quote).offers) == 1
    quotes.record_decline(db, load(db, quote).rate_requests[0], "no space", Actor.partner(partner))
    db.commit()
    quote = load(db, quote)
    assert (quote.rate_requests[0].status, quote.rate_requests[0].decline_reason) == ("declined", "no space")
    assert quote.offers == []


# --- Comparing ----------------------------------------------------------------------------------------------


def test_tags_name_real_numbers(client, db):
    quote = new_quote(client)
    offer(client, quote, new_partner(db, "Slow"), 1000, transit_days=30)
    one = client.get(f"{API}/quotes/{quote['id']}").json()
    assert tags(one) == {"Slow": []}  # nothing to compare with yet
    offer(client, quote, new_partner(db, "Quick"), 1040, transit_days=21)
    out = offer(client, quote, new_partner(db, "Dear"), 1500, transit_days=20)
    assert tags(out) == {"Slow": ["cheapest"], "Quick": ["recommended"], "Dear": ["fastest"]}
    quick = next(o for o in out["offers"] if o["partner"]["company"] == "Quick")
    assert quick["tag_reason"] == "4% above the cheapest, but 9 days faster."


def test_expired_and_unchecked_offers_are_not_compared(client, db):
    quote = new_quote(client, ready_on=days(20).isoformat())
    offer(client, quote, new_partner(db, "Old"), 500, transit_days=1, valid_until=days(-1).isoformat())
    from_email(db, quote, new_partner(db, "Unchecked"), 600, transit_days=2)
    offer(client, quote, new_partner(db, "Short"), 1000, transit_days=20, valid_until=days(5).isoformat())
    out = client.get(f"{API}/quotes/{quote['id']}").json()
    assert tags(out) == {"Old": ["expired"], "Unchecked": [], "Short": ["expires_before_ready"]}
    out = offer(client, quote, new_partner(db, "Fine"), 1100, transit_days=20, valid_until=days(20).isoformat())
    assert tags(out)["Short"] == ["cheapest", "recommended", "expires_before_ready"]
    assert tags(out)["Fine"] == []


def test_mixed_currencies_and_missing_rates(client, db):
    quote = new_quote(client)
    offer(client, quote, new_partner(db, "Dollar"), 1000)
    offer(client, quote, new_partner(db, "Dirham"), 3000, "AED")  # 3000 x 0.2723 = 816.90
    out = offer(client, quote, new_partner(db, "Yen"), 90000, "JPY")
    base = {o["partner"]["company"]: o["total_base"] for o in out["offers"]}
    assert base == {"Dollar": 1000, "Dirham": 816.9, "Yen": None}
    assert out["best_offer"] == 816.9
    assert tags(out) == {"Dollar": [], "Dirham": ["cheapest", "recommended"], "Yen": []}
    dirham = next(o for o in out["offers"] if o["partner"]["company"] == "Dirham")
    assert "1 offer could not be compared" in dirham["tag_reason"]

    yen = next(o["id"] for o in out["offers"] if o["currency"] == "JPY")
    r = price(client, quote, 1200, yen)
    assert r.status_code == 400 and "Settings" in r.json()["detail"]
    company = settings_store.company(db)
    company.exchange_rates["JPY"] = 0.0065
    settings_store.save_company(db, company)
    db.commit()
    assert price(client, quote, 1200, yen).json()["cost_total"] == 585


def test_only_unconvertible_offers_give_no_best_offer(client, db):
    quote = new_quote(client)
    offer(client, quote, new_partner(db, "One"), 90000, "JPY")
    out = offer(client, quote, new_partner(db, "Two"), 80000, "JPY")
    assert out["best_offer"] is None
    assert tags(out)["Two"] == ["cheapest", "recommended"]  # same currency, so still comparable


def test_lane_history(client, db):
    for i, total in enumerate((1000, 1200, 2000)):
        earlier = new_quote(client, origin="shanghai ", destination="JEDDAH")
        offer(client, earlier, new_partner(db, f"P{i}"), total)
    offer(client, new_quote(client, mode="air"), new_partner(db, "Air"), 9000)
    from_email(db, earlier, new_partner(db, "Unchecked"), 1)
    quote = new_quote(client)
    lane = offer(client, quote, new_partner(db, "Now"), 50)["lane"]
    assert (lane["sample"], lane["low"], lane["median"], lane["high"]) == (3, 1000, 1200, 2000)
    assert (lane["last_total"], lane["last_partner"]) == (2000, "P2")


# --- Price ------------------------------------------------------------------------------------------------


def test_send_needs_a_price_an_address_and_a_live_date(client, db):
    quote = new_quote(client, contact_email=None)
    url = f"{API}/quotes/{quote['id']}/send"
    assert "price" in client.post(url, json={}).json()["detail"]
    assert price(client, quote, 100, valid_until=days(-1).isoformat()).status_code == 400
    assert price(client, quote, 0).status_code == 400
    assert price(client, quote, 100).status_code == 200
    assert "email" in client.post(url, json={}).json()["detail"]
    client.patch(f"{API}/quotes/{quote['id']}", json={"contact_email": "ann@acme.com"})
    row = load(db, quote)
    row.valid_until = days(-1)
    db.commit()
    assert "valid until" in client.post(url, json={}).json()["detail"]
    price(client, quote, 100)
    out = client.post(url, json={"message": "Hi Ann, as promised."})
    assert out.status_code == 200
    assert client.post(url, json={}).status_code == 200  # a second click replaces the first
    first, second = mail(db, "quote")
    assert (first.status, second.status) == ("dismissed", "scheduled")
    assert first.body.startswith("Hi Ann, as promised.") and out.json()["customer_url"] in first.body


def test_changing_a_sent_price_takes_the_old_one_down(client, db):
    quote, _ = sent_quote(client, db)
    offer_id = quote["selected_offer_id"]
    same = price(client, quote, 2817.5, offer_id, valid_until=quote["valid_until"]).json()
    assert same["stage"] == "quoted"  # saved without changes
    out = price(client, quote, 2700, offer_id).json()
    assert (out["stage"], out["sent_at"]) == ("sourcing", None)


def test_an_email_with_the_old_price_is_stopped(client, db):
    quote = new_quote(client)
    price(client, quote, 100)
    client.post(f"{API}/quotes/{quote['id']}/send", json={})
    price(client, quote, 120)
    assert mail(db, "quote")[0].status == "dismissed"


def test_a_price_changed_while_the_email_was_leaving_does_not_go_live(client, db):
    quote = new_quote(client)
    price(client, quote, 100)
    client.post(f"{API}/quotes/{quote['id']}/send", json={})
    (item,) = mail(db, "quote")
    item.status = "sending"
    db.commit()
    price(client, quote, 120)
    quotes.mark_sent(db, db.get(OutboxItem, item.id))
    db.commit()
    assert (load(db, quote).stage, load(db, quote).sent_at) == ("new", None)


# --- Won and lost -------------------------------------------------------------------------------------------


def test_deciding_twice_is_harmless_and_changing_your_mind_is_not(client, db):
    quote, _ = sent_quote(client, db)
    first = outcome(client, quote, "won").json()
    second = outcome(client, quote, "won").json()
    assert first["shipment_id"] == second["shipment_id"]
    assert db.scalar(select(func.count(Shipment.id))) == 1 and len(mail(db, "outcome_notice")) == 1
    assert outcome(client, quote, "lost").status_code == 409


def test_won_needs_something_agreed(client, db):
    quote = new_quote(client)
    assert outcome(client, quote, "won").status_code == 409
    price(client, quote, 100)
    out = outcome(client, quote, "won").json()
    assert out["stage"] == "won" and out["shipment_id"]


def test_won_without_a_chosen_offer_tells_nobody_they_lost(client, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    deliver(db, "rate_request")
    price(client, quote, 100)
    outcome(client, quote, "won")
    assert mail(db, "outcome_notice") == []
    request = load(db, quote).rate_requests[0]
    assert (request.status, request.outcome) == ("closed", None)


def test_lost(client, db):
    quote = new_quote(client)
    asked, unsent, said_no = new_partner(db, "Asked"), new_partner(db, "Unsent"), new_partner(db, "No")
    ask(client, quote, asked, said_no)
    deliver(db, "rate_request")
    ask(client, quote, unsent)
    request = next(r for r in load(db, quote).rate_requests if r.partner_id == said_no.id)
    quotes.record_decline(db, request, "", Actor.partner(said_no))
    db.commit()
    out = outcome(client, quote, "lost", reason="Too expensive").json()
    assert (out["stage"], out["lost_reason"], out["shipment_id"]) == ("lost", "Too expensive", None)
    assert [i.partner_id for i in mail(db, "outcome_notice")] == [asked.id]
    assert mail(db, "rate_request")[-1].status == "dismissed"  # nobody is asked about a closed quote
    statuses = {r["partner"]["company"]: r["status"] for r in out["rate_requests"]}
    assert statuses == {"Asked": "closed", "Unsent": "closed", "No": "declined"}


def test_partners_are_not_told_when_the_person_says_so(client, db):
    quote, _ = sent_quote(client, db)
    outcome(client, quote, "won", notify_partners=False)
    assert mail(db, "outcome_notice") == []


def test_a_closed_quote_rejects_changes(client, db):
    quote, partner = sent_quote(client, db)
    offer_id = quote["selected_offer_id"]
    request_id = quote["rate_requests"][0]["id"]
    outcome(client, quote, "won")
    url = f"{API}/quotes/{quote['id']}"
    body = {"partner_id": partner.id, "currency": "USD", "lines": [{"label": "x", "amount": 1}]}
    for response in (
        price(client, quote, 1, offer_id),
        client.post(f"{url}/offers", json=body),
        client.patch(f"{url}/offers/{offer_id}", json={}),
        client.delete(f"{url}/offers/{offer_id}"),
        client.post(f"{url}/send", json={}),
        client.post(f"{url}/request-rates", json={"partner_ids": [partner.id]}),
        client.post(f"{url}/rate-requests/{request_id}/remind"),
        client.patch(url, json={"weight_kg": 1}),
    ):
        assert response.status_code == 409 and "already marked as won" in response.json()["detail"]
    assert client.patch(url, json={"contact_name": "Ann"}).status_code == 200
    assert quotes.merge_fields(db, load(db, quote), {"hs_code": "1"}, {}, AGENT) == []


def test_two_people_accepting_at_once_make_one_shipment(client, db, owner):
    quote, _ = sent_quote(client, db)
    start, errors = threading.Barrier(2), []

    def press(actor_for):
        try:
            with SessionLocal() as session:
                tenancy.use(session, 1)
                row = session.get(Quote, quote["id"])
                actor = actor_for(session)
                start.wait(timeout=10)
                quotes.decide(session, row, "won", None, actor)
                session.commit()
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    people = [lambda s: Actor.user(s.get(User, owner.id)), lambda _: Actor.customer("Omar")]
    workers = [threading.Thread(target=press, args=(p,)) for p in people]
    for w in workers:
        w.start()
    for w in workers:
        w.join(timeout=30)
    if engine.dialect.name == "postgresql":
        assert errors == []
    db.expire_all()
    assert db.scalar(select(func.count(Shipment.id))) == 1
    assert db.scalar(select(func.count(Event.id)).where(Event.verb == "won")) == 1


# --- Lists, notes, access ------------------------------------------------------------------------------------


def test_list_filters_and_literal_search(client):
    new_quote(client, commodity="100% cotton")
    new_quote(client, commodity="Steel_pipes", contact_email="bob@other.com")
    page = client.get(f"{API}/quotes").json()
    assert page["total"] == 2 and page["items"][0]["ref"] == "Q-1002"

    def found(**params):
        return [q["ref"] for q in client.get(f"{API}/quotes", params=params).json()["items"]]

    assert found(q="0% c") == ["Q-1001"] and found(q="%") == ["Q-1001"] and found(q="_") == ["Q-1002"]
    assert found(q="al noor") == ["Q-1001"] and found(q="q-1002") == ["Q-1002"]
    assert found(stage="won") == [] and len(found(stage="new")) == 2
    assert found(customer_id=page["items"][0]["customer"]["id"]) == ["Q-1002"]
    assert client.get(f"{API}/quotes", params={"limit": 1, "offset": 1}).json()["items"][0]["ref"] == "Q-1001"


def test_the_list_takes_the_same_queries_however_long_it_is(client, db):
    from sqlalchemy import event as sa_event

    def queries() -> int:
        seen = []
        listener = lambda *args: seen.append(args[2])  # noqa: E731
        sa_event.listen(engine, "before_cursor_execute", listener)
        client.get(f"{API}/quotes")
        sa_event.remove(engine, "before_cursor_execute", listener)
        return len(seen)

    offer(client, new_quote(client), new_partner(db, "A"), 1)
    few = queries()
    for i in range(5):
        offer(client, new_quote(client, contact_email=f"a@c{i}.com"), new_partner(db, f"B{i}"), 1)
    assert queries() == few


def test_notes(client):
    quote = new_quote(client)
    note = client.post(f"{API}/quotes/{quote['id']}/notes", json={"text": "Call back Monday"}).json()
    assert (note["verb"], note["actor_name"]) == ("note", "Owner")
    assert client.get(f"{API}/quotes/{quote['id']}/events").json()[0]["id"] == note["id"]


def test_viewers_can_look_but_not_touch(client, db, anon):
    quote = new_quote(client)
    viewer = TestClient(fastapi_app)
    token = security.issue_token(db, make_user(db, "viewer", "viewer@example.com"), 1)
    viewer.headers["Authorization"] = f"Bearer {token}"
    url = f"{API}/quotes/{quote['id']}"
    assert viewer.get(url).status_code == 200
    assert viewer.patch(url, json={"origin": "X"}).status_code == 403
    assert viewer.post(f"{url}/outcome", json={"outcome": "won"}).status_code == 403
    assert viewer.post(f"{API}/partners", json={"company": "X", "email": "x@x.com"}).status_code == 403
    assert anon.get(url).status_code == 401
