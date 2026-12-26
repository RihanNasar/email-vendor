from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.db import utcnow
from app.domain.models import Invoice, Milestone, Offer, Partner, Quote, RateRequest, Shipment
from app.services import partners
from tests.quote_factories import API, ask, days, deliver, load, new_partner, new_quote, offer


def upload(client, data, name="vendors.csv"):
    data = data.encode() if isinstance(data, str) else data
    return client.post(f"{API}/partners/import", files={"file": (name, data, "text/csv")})


def card(db, partner):
    return partners.scorecards(db, [partner.id])[partner.id]


def bare_quote(db, n, **extra) -> Quote:
    quote = Quote(ref=f"Q-{n}", items=[], **extra)
    db.add(quote)
    db.flush()
    return quote


# --- Scorecards ---------------------------------------------------------------------------------------


def test_scorecard_by_hand(db):
    us, rival = new_partner(db, "Us"), new_partner(db, "Rival")
    asked = datetime(2030, 1, 1, 8)
    # Answered after 2, 4 and 12 hours (one of them a no), one silence, one that never left our outbox.
    for n, (status, hours) in enumerate([("answered", 2), ("closed", 4), ("declined", 12), ("sent", None)]):
        quote = bare_quote(db, n, stage="sourcing")
        answered = asked + timedelta(hours=hours) if hours else None
        db.add(RateRequest(quote_id=quote.id, partner_id=us.id, status=status, sent_at=asked, responded_at=answered))
        if n < 2:
            mine = Offer(quote_id=quote.id, partner_id=us.id, currency="USD", total=[1000, 1200][n], lines=[])
            db.add(mine)
            db.add(Offer(quote_id=quote.id, partner_id=rival.id, currency="USD", total=1000, lines=[]))
            db.flush()
            if n == 0:
                quote.stage, quote.selected_offer_id = "won", mine.id
    db.add(RateRequest(quote_id=bare_quote(db, 9).id, partner_id=us.id, status="queued"))

    on, late = datetime(2030, 2, 1, 23), datetime(2030, 2, 2, 1)
    planned = on.date()
    for n, (steps, eta, delivered_at) in enumerate(
        [
            ([("delivered", planned, on)], None, on),
            ([("delivered", planned, late)], planned, late),
            ([("arrived", planned, on), ("delivered", None, late)], None, late),
            ([("arrived", None, on), ("delivered", None, late)], planned, late),  # arrival kept the ETA
            ([("delivered", None, late)], planned, late),  # delivered after the ETA proves nothing
            ([], None, on),  # nothing was promised
        ]
    ):
        row = Shipment(ref=f"S-{n}", partner_id=us.id, status="delivered", eta=eta, delivered_at=delivered_at)
        row.milestones = [
            Milestone(position=i, code=c, label=c, planned_on=p, done_at=d) for i, (c, p, d) in enumerate(steps)
        ]
        db.add(row)
    db.add(Shipment(ref="S-8", partner_id=us.id, status="in_transit"))
    db.add(Shipment(ref="S-9", partner_id=us.id, status="cancelled"))

    for n, (expected, findings) in enumerate([(100, []), (100, [{"kind": "amount"}]), (None, [])]):
        db.add(
            Invoice(
                number=str(n), partner_id=us.id, currency="USD", total=100, expected_total=expected, findings=findings
            )
        )
    db.commit()

    c = card(db, us)
    assert (c.requests, c.answered, c.response_rate_pct, c.median_response_hours) == (4, 3, 75, 4)
    assert (c.offers, c.wins, c.win_rate_pct, c.price_index) == (2, 1, 50, 1.1)
    assert (c.shipments, c.on_time_pct) == (7, 75)
    assert (c.invoices, c.invoice_accuracy_pct) == (3, 50)
    # .35*75 + .25*75 + .20*50 + .20*(100 - 0.1*200)
    assert c.score == round(26.25 + 18.75 + 10 + 16)
    assert card(db, rival).price_index == 1.0 and card(db, rival).score is None


def test_an_empty_scorecard_has_no_percentages(db):
    c = card(db, new_partner(db))
    assert c.requests == 0
    assert {c.response_rate_pct, c.win_rate_pct, c.price_index, c.on_time_pct, c.invoice_accuracy_pct, c.score} == {
        None
    }


def test_price_index_leaves_out_what_cannot_be_compared(db):
    us, rival = new_partner(db, "Us"), new_partner(db, "Rival")
    quote = bare_quote(db, 1)
    db.add(Offer(quote_id=quote.id, partner_id=us.id, currency="USD", total=1000, lines=[]))
    db.add(Offer(quote_id=quote.id, partner_id=rival.id, currency="JPY", total=5, lines=[]))
    db.commit()
    assert card(db, us).price_index == 1.0
    assert card(db, rival).price_index is None


def test_scoring_does_not_leave_half_loaded_shipments_behind(db):
    """Regression: the milestones used for scoring must not replace the shipment's full list."""
    partner = new_partner(db)
    row = Shipment(ref="S-1", partner_id=partner.id, status="delivered")
    row.milestones = [Milestone(position=i, code=c, label=c) for i, c in enumerate(("booked", "arrived", "delivered"))]
    db.add(row)
    db.commit()
    db.expire_all()
    card(db, partner)
    assert len(db.get(Shipment, row.id).milestones) == 3


# --- Finding and checking ---------------------------------------------------------------------------------


def test_find_by_email(db):
    one = new_partner(db, "Gulf Line", "Rates@GulfLine.com")
    new_partner(db, "Two A", "a@two.com")
    new_partner(db, "Two B", "b@two.com")
    new_partner(db, "Free", "somebody@gmail.com")
    assert partners.find_by_email(db, "rates@gulfline.com").id == one.id
    assert partners.find_by_email(db, "ops@GULFLINE.com").id == one.id
    assert partners.find_by_email(db, "c@two.com") is None
    assert partners.find_by_email(db, "other@gmail.com") is None
    assert partners.find_by_email(db, "x@notgulfline.com") is None


@pytest.mark.parametrize(
    ("licence", "insurance", "expected"),
    [(None, None, "unknown"), (400, None, "ok"), (400, 30, "expiring"), (400, -1, "expired"), (0, None, "expiring")],
)
def test_compliance(licence, insurance, expected):
    partner = Partner(
        license_expires_on=None if licence is None else days(licence),
        insurance_expires_on=None if insurance is None else days(insurance),
    )
    assert partners.compliance(partner) == expected
    assert bool(partners.blocked_reason(partner)) == (expected == "expired")


# --- Suggestions ---------------------------------------------------------------------------------------------


def test_suggestions_put_the_best_match_first(client, db):
    lane = [{"origin": "Shanghai", "destination": "Jedda"}]
    best = new_partner(db, "Best", modes=["sea"], lanes=lane)
    to_ksa = new_partner(db, "Any origin", modes=["sea"], lanes=[{"origin": "", "destination": "KSA"}])
    new_partner(db, "Air only", modes=["air"])
    broker = new_partner(db, "Broker", kind="customs_broker")
    new_partner(db, "Expired", modes=["sea"], lanes=lane, insurance_expires_on=days(-1))
    new_partner(db, "Gone", active=False)
    earlier = new_quote(client)
    ask(client, earlier, best)
    deliver(db, "rate_request")
    request = load(db, earlier).rate_requests[0]
    request.sent_at = utcnow() - timedelta(hours=3)
    db.commit()
    out = offer(client, earlier, best, 100)
    client.put(
        f"{API}/quotes/{earlier['id']}/price",
        json={"offer_id": out["offers"][0]["id"], "currency": "USD", "lines": [{"label": "x", "amount": 200}]},
    )
    client.post(f"{API}/quotes/{earlier['id']}/outcome", json={"outcome": "won"})

    quote = new_quote(client)
    ask(client, quote, to_ksa)
    found = client.get(f"{API}/quotes/{quote['id']}/partner-suggestions").json()
    names = [f["partner"]["company"] for f in found]
    assert names[:2] == ["Best", "Any origin"] and names[-1] == "Expired" and "Gone" not in names
    assert found[0]["reasons"] == [
        "Runs Shanghai to Jedda",
        "Handles sea freight",
        "Won 1 job on this lane",
        "Answered 1 of 1 request, usually within 3 hours",
    ]
    assert found[1]["already_asked"] and not found[0]["already_asked"]
    assert found[-1]["blocked_reason"].startswith("Insurance expired on")

    customs = new_quote(client, kind="customs")
    found = client.get(f"{API}/quotes/{customs['id']}/partner-suggestions").json()
    assert found[0]["partner"]["id"] in (broker.id, best.id)
    assert "Customs broker" in next(f for f in found if f["partner"]["id"] == broker.id)["reasons"]


def test_places_match_whole_words_only():
    assert partners._same_place("Jeddah", "Jeddah, Saudi Arabia")
    assert partners._same_place("KSA", None, "Saudi Arabia")
    assert not partners._same_place("US", "Russia")
    assert not partners._same_place("", "Jeddah")


# --- Editing ----------------------------------------------------------------------------------------------------


def test_create_edit_and_unique_email(client, db):
    body = {"company": "Gulf Line", "email": "Rates@Gulf.com", "lanes": [{"origin": "", "destination": " "}]}
    made = client.post(f"{API}/partners", json=body).json()
    assert made["email"] == "rates@gulf.com" and made["lanes"] == [] and made["compliance"] == "unknown"
    r = client.post(f"{API}/partners", json={"company": "Copy", "email": "RATES@gulf.COM"})
    assert r.status_code == 409 and "Gulf Line" in r.json()["detail"]
    other = client.post(f"{API}/partners", json={"company": "Other", "email": "o@o.com"}).json()
    assert client.patch(f"{API}/partners/{other['id']}", json={"email": "rates@gulf.com"}).status_code == 409
    url = f"{API}/partners/{made['id']}"
    out = client.patch(url, json={"rating": 5, "phone": None, "company": None}).json()
    assert (out["rating"], out["company"]) == (5, "Gulf Line")
    assert client.patch(url, json={"phone": "1" * 60}).status_code == 400
    assert client.get(f"{url}/events").json()[0]["text"] == "Changed rating"
    assert client.get(f"{API}/partners/999").status_code == 404


def test_reset_link(client, db):
    partner = new_partner(db)
    before = client.get(f"{API}/partners/{partner.id}").json()["portal_url"]
    assert client.post(f"{API}/partners/{partner.id}/reset-link").json()["portal_url"] != before


def test_delete_keeps_partners_with_history(client, db):
    fresh, used = new_partner(db, "Fresh"), new_partner(db, "Used")
    offer(client, new_quote(client), used, 100)
    for partner in (fresh, used):
        assert client.delete(f"{API}/partners/{partner.id}").json() == {"ok": True}
    db.expire_all()
    assert [(p.company, p.active) for p in db.scalars(select(Partner))] == [("Used", False)]
    assert client.get(f"{API}/partners").json()["total"] == 0
    assert client.get(f"{API}/partners?active=false").json()["total"] == 1


def test_list_search_and_offers(client, db):
    new_partner(db, "Alpha_1", kind="trucker")
    beta = new_partner(db, "Beta", preferred=True)
    names = [p["company"] for p in client.get(f"{API}/partners").json()["items"]]
    assert names == ["Beta", "Alpha_1"]
    assert client.get(f"{API}/partners", params={"q": "_"}).json()["total"] == 1
    assert client.get(f"{API}/partners", params={"kind": "trucker"}).json()["total"] == 1
    quote = new_quote(client)
    offer(client, quote, beta, 300, "AED", valid_until=days(-1).isoformat())
    (row,) = client.get(f"{API}/partners/{beta.id}/offers").json()
    assert (row["total_base"], row["tags"], row["selected"]) == (81.69, ["expired"], False)


# --- Import -----------------------------------------------------------------------------------------------------------


def test_import(client, db):
    old = new_partner(db, "Old Name", "OLD@one.com", phone="111", notes="keep me")
    data = (
        "Vendor Name;Contact Person;E-mail;Mobile;Type;Rating;Unknown\n"
        "New Co;Ann;new@co.com;+1 22;Trucking;4;x\n"
        "\n"
        "Renamed;;old@ONE.com;;;;\n"
        ";Bob;bob@x.com;;;;\n"
        "No Mail;;;;;;\n"
        "Bad;;not-an-address;;;;\n"
        "Stars;;s@s.com;;;nine;\n"
        "New Co;Anna;NEW@co.com;;;;\n"
    )
    result = upload(client, data).json()
    assert (result["created"], result["updated"]) == (1, 1)
    assert result["errors"] == [
        "Row 5: no company name",
        "Row 6: no email address",
        'Row 7: "not-an-address" is not an email address',
        'Row 8: the rating "nine" is not a number from 1 to 5',
    ]
    db.expire_all()
    new = db.scalar(select(Partner).where(Partner.email == "new@co.com"))
    assert (new.company, new.contact_name, new.kind, new.rating, new.phone) == ("New Co", "Anna", "trucker", 4, "+1 22")
    old = db.get(Partner, old.id)
    assert (old.company, old.phone, old.notes, old.kind) == ("Renamed", "111", "keep me", "carrier")
    again = upload(client, "company,email\nRenamed,old@one.com\n").json()
    assert again == {"created": 0, "updated": 0, "errors": []}


@pytest.mark.parametrize("encoding", ["utf-8-sig", "cp1252", "utf-16"])
def test_import_encodings(client, db, encoding):
    assert upload(client, "name,email\nCafé Müller,a@b.com\n".encode(encoding)).json()["created"] == 1
    assert db.scalar(select(Partner.company)) == "Café Müller"


def test_import_refuses_what_it_cannot_use(client):
    assert "Excel" in upload(client, b"PK\x03\x04rest").json()["detail"]
    assert upload(client, b"").status_code == 400
    assert "Email" in upload(client, "company,phone\nA,1\n").json()["detail"]
    rows = "".join(f"C{i},c{i}@x.com\n" for i in range(5001))
    r = upload(client, "company,email\n" + rows)
    assert r.status_code == 400 and "5,001" in r.json()["detail"]
    r = upload(client, "company,email\n" + rows[: rows.index("C5000")])
    assert r.json()["created"] == 5000


def test_import_understands_vendor_types():
    kinds = {
        "Customs Broker": "customs_broker",
        "Freight Forwarder": "forwarder",
        "Shipping line": "carrier",
        "trucker": "trucker",
        "Warehouse": "warehouse",
        "dealer": "dealer",
        "Supplier": "supplier",
        "misc": None,
    }
    assert {text: partners._kind(text) for text in kinds} == kinds


def test_blocked_reason_keeps_month_names(db):
    from datetime import date

    from app.services import partners

    partner = new_partner(db, "Lapsed")
    partner.insurance_expires_on = date(2020, 12, 19)
    assert partners.blocked_reason(partner) == "Insurance expired on 19 Dec 2020"
