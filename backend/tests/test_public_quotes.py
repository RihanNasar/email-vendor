import pytest
from sqlalchemy import func, select

from app.domain.models import Event, Shipment
from app.services import links
from tests.quote_factories import (
    API,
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
    token_of,
)

OFFER = {"currency": "USD", "lines": [{"label": "Freight", "amount": 2450}], "transit_days": 21}


def rate(token, end=""):
    return f"{API}/public/rate/{token}{end}"


def customer_page(db, quote, end=""):
    return f"{API}/public/quote/{load(db, quote).public_token}{end}"


# --- Vendors --------------------------------------------------------------------------------------------


def test_a_vendor_sees_the_job_and_nothing_else(client, anon, db):
    quote = new_quote(
        client,
        commodity="Tiles for Al Noor Trading",
        delivery_address="Al Noor warehouse",
        cargo_value=55555,
        cargo_currency="USD",
        special_instructions="Ask for Omar",
    )
    us, rival = new_partner(db, "Gulf Line"), new_partner(db, "Red Sea Shipping")
    ask(client, quote, us, rival, note="omar@al-noor-trading.com wants it fast")
    chosen = offer(client, quote, rival, 2222)["offers"][0]["id"]
    price(client, quote, 3333, chosen)
    token = token_of(db, quote, us)
    for response in (anon.get(rate(token)), anon.post(rate(token, "/offer"), json=OFFER)):
        assert response.status_code == 200, response.text
        text = response.text.lower()
        for secret in ("omar", "noor", "red sea", "redsea", "2222", "3333", "55555", "margin", "cost"):
            assert secret not in text, secret
    body = response.json()
    assert (body["ref"], body["partner_company"], body["status"]) == ("Q-1001", "Gulf Line", "answered")
    assert body["cargo"]["weight_kg"] == 12000 and body["my_offer"]["lines"][0]["amount"] == 2450
    assert "/p/hub/" in body["hub_url"]


def test_opening_is_recorded_once(client, anon, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    deliver(db, "rate_request")
    token = token_of(db, quote, partner)
    assert anon.get(rate(token)).json()["status"] == "viewed"
    first = load(db, quote).rate_requests[0].viewed_at
    anon.get(rate(token))
    assert load(db, quote).rate_requests[0].viewed_at == first
    assert db.scalar(select(func.count(Event.id)).where(Event.verb == "request_viewed")) == 1


def test_sending_again_replaces_and_double_clicks_do_not(client, anon, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    token = token_of(db, quote, partner)
    anon.post(rate(token, "/offer"), json=OFFER)
    anon.post(rate(token, "/offer"), json=OFFER)
    assert db.scalar(select(func.count(Event.id)).where(Event.entity_type == "quote", Event.verb.like("offer%"))) == 1
    r = anon.post(rate(token, "/offer"), json={**OFFER, "lines": [{"label": "Freight", "amount": 2600}]})
    assert r.json()["my_offer"]["lines"][0]["amount"] == 2600
    (row,) = load(db, quote).offers
    assert (row.total, row.source, row.needs_review) == (2600, "portal", False)


def test_declining_and_changing_your_mind(client, anon, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    token = token_of(db, quote, partner)
    assert anon.post(rate(token, "/decline"), json={"reason": "No space"}).json()["status"] == "declined"
    assert anon.post(rate(token, "/decline"), json={}).status_code == 200
    assert anon.post(rate(token, "/offer"), json=OFFER).json()["status"] == "answered"
    assert anon.post(rate(token, "/decline"), json={}).json()["my_offer"] is None
    assert load(db, quote).offers == []


def test_a_closed_request_takes_no_prices(client, anon, db):
    quote, partner = sent_quote(client, db)
    token = token_of(db, quote, partner)
    client.post(f"{API}/quotes/{quote['id']}/outcome", json={"outcome": "won"})
    for end, body in (("/offer", OFFER), ("/decline", {})):
        r = anon.post(rate(token, end), json=body)
        assert r.status_code == 409 and "closed" in r.json()["detail"]
    page = anon.get(rate(token)).json()
    assert (page["status"], page["outcome"]) == ("closed", "won")


def test_an_expired_quote_takes_no_prices(client, anon, db):
    quote, partner = sent_quote(client, db)
    row = load(db, quote)
    row.valid_until = days(-1)
    db.commit()
    assert anon.post(rate(token_of(db, quote, partner), "/offer"), json=OFFER).status_code == 409


def test_our_own_notes_on_an_offer_stay_with_us(client, anon, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    offer(client, quote, partner, 100, notes="They always pad 10%")
    assert "pad" not in anon.get(rate(token_of(db, quote, partner))).text


@pytest.mark.parametrize(
    ("text", "refused"),
    [
        ("Pay to IBAN SA03 8000 0000 6080 1016 7519", True),
        ("GB82 WEST 1234 5698 7654 32", True),
        ("Our new bank account is below", True),
        ("Account no. 12345678", True),
        ("In20 days from port city. Swift delivery. Container MSCU1234567", False),
        ("Rate on account of peak season, HS 6907.21", False),
        (None, False),
    ],
)
def test_bank_details_are_refused(text, refused):
    if refused:
        with pytest.raises(Exception, match="bank details"):
            links.refuse_bank_details(text)
    else:
        links.refuse_bank_details(text)


def test_bad_offers(client, anon, db):
    quote, partner = new_quote(client), new_partner(db)
    ask(client, quote, partner)
    url = rate(token_of(db, quote, partner), "/offer")
    assert anon.post(url, json={**OFFER, "iban": "x"}).status_code == 422
    assert anon.post(url, json={**OFFER, "notes": "IBAN: 123"}).status_code == 400
    assert anon.post(url, json={**OFFER, "lines": [{"label": "x", "amount": 0}]}).status_code == 400
    assert load(db, quote).offers == []


@pytest.mark.parametrize("path", ["rate/nope", "quote/nope"])
def test_unknown_links(anon, path):
    r = anon.get(f"{API}/public/{path}")
    assert r.status_code == 404 and "link" in r.json()["detail"]


# --- Hiding the customer --------------------------------------------------------------------------------------


def test_redaction_keeps_places_and_goods_readable(client, db):
    quote = new_quote(client, commodity="steel coils", special_instructions="Ask Rose. Steel grade A.")
    row = load(db, quote)
    row.customer.name, row.contact_name = "Shanghai Co", "Rose Steel"
    cargo = links.vendor_cargo(row)
    assert (cargo.origin, cargo.commodity) == ("Shanghai", "steel coils")
    assert "Rose" not in cargo.special_instructions


# --- Customers ----------------------------------------------------------------------------------------------------


def test_the_page_only_exists_once_a_price_was_sent(client, anon, db):
    quote = new_quote(client)
    assert anon.get(customer_page(db, quote)).status_code == 404
    price(client, quote, 3000)
    assert anon.get(customer_page(db, quote)).status_code == 404
    client.post(f"{API}/quotes/{quote['id']}/send", json={})
    assert anon.get(customer_page(db, quote)).status_code == 404  # still in the undo window
    deliver(db, "quote")
    assert anon.get(customer_page(db, quote)).json()["status"] == "open"


def test_customer_accepts(client, anon, db):
    quote, _ = sent_quote(client, db, terms="Payment in 30 days")
    rival = new_partner(db, "Red Sea Shipping")
    offer(client, quote, rival, 2700)
    first = anon.get(customer_page(db, quote))
    accepted = anon.post(customer_page(db, quote, "/decision"), json={"decision": "accept", "note": "PO 77"})
    for response in (first, accepted):
        assert response.status_code == 200, response.text
        for secret in ("2450", "2,450", "2700", "gulf", "red sea", "cost", "margin", "offer"):
            assert secret not in response.text.lower(), secret
    body = accepted.json()
    assert (body["status"], body["total"], body["transit_days"]) == ("accepted", 2817.5, 21)
    assert body["terms"] == "Payment in 30 days" and "/p/track/" in body["tracking_url"]
    assert anon.post(customer_page(db, quote, "/decision"), json={"decision": "accept"}).status_code == 200
    assert anon.post(customer_page(db, quote, "/decision"), json={"decision": "decline"}).status_code == 409
    client.post(f"{API}/quotes/{quote['id']}/outcome", json={"outcome": "won"})
    assert db.scalar(select(func.count(Shipment.id))) == 1

    # Nobody on our side has seen this yet, so the notes to vendors wait for a person.
    notices = mail(db, "outcome_notice")
    assert len(notices) == 2 and {i.status for i in notices} == {"pending"}
    won = db.scalar(select(Event).where(Event.verb == "won", Event.entity_type == "quote"))
    assert (won.actor_type, won.actor_name) == ("customer", "Omar Hassan") and "PO 77" in won.text
    assert db.scalar(select(func.count(Event.id)).where(Event.verb == "price_viewed")) == 1


def test_customer_declines(client, anon, db):
    quote, _ = sent_quote(client, db)
    r = anon.post(customer_page(db, quote, "/decision"), json={"decision": "decline", "note": "Too slow"})
    assert r.json()["status"] == "declined" and r.json()["tracking_url"] is None
    assert load(db, quote).lost_reason == "Too slow"
    assert anon.post(customer_page(db, quote, "/decision"), json={"decision": "accept"}).status_code == 409


def test_an_expired_price_cannot_be_accepted(client, anon, db):
    quote, _ = sent_quote(client, db)
    row = load(db, quote)
    row.valid_until = days(-1)
    db.commit()
    assert anon.get(customer_page(db, quote)).json()["status"] == "expired"
    r = anon.post(customer_page(db, quote, "/decision"), json={"decision": "accept"})
    assert r.status_code == 409 and "expired" in r.json()["detail"]
    assert load(db, quote).stage == "quoted"


def test_a_price_being_changed_cannot_be_seen_or_accepted(client, anon, db):
    quote, _ = sent_quote(client, db)
    price(client, quote, 9999, quote["selected_offer_id"])
    r = anon.get(customer_page(db, quote))
    assert r.status_code == 409 and "9999" not in r.text and "updating" in r.json()["detail"]
    assert anon.post(customer_page(db, quote, "/decision"), json={"decision": "accept"}).status_code == 409
    client.post(f"{API}/quotes/{quote['id']}/send", json={})
    deliver(db, "quote")
    assert anon.get(customer_page(db, quote)).json()["total"] == 9999
