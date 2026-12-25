import pytest
from sqlalchemy import func, select

from app.domain import settings_store
from app.domain.models import Customer, Quote, Shipment
from app.services import customers
from tests.quote_factories import API, new_quote


def test_resolve_finds_before_it_creates(db):
    first = customers.resolve(db, email="Omar@Al-Noor-Trading.com", name="Omar Hassan")
    assert (first.name, first.contact_name, first.domain) == ("Al Noor Trading", "Omar Hassan", "al-noor-trading.com")
    assert customers.resolve(db, email="omar@al-noor-trading.COM").id == first.id
    assert customers.resolve(db, email="sara@al-noor-trading.com").id == first.id
    assert db.scalar(select(func.count(Customer.id))) == 1


def test_free_mail_matches_on_the_address_only(db):
    one = customers.resolve(db, email="ann.lee@gmail.com")
    two = customers.resolve(db, email="bob@gmail.com", name="Bob Stone")
    assert (one.name, one.domain, two.name) == ("Ann Lee", None, "Bob Stone")
    assert one.id != two.id


def test_our_own_people_are_not_customers(db):
    settings_store.put(db, "mailbox", {"email_address": "ops@ourfreight.com"})
    assert customers.resolve(db, email="colleague@ourfreight.com") is None
    # A small company on Gmail must still be able to have customers on Gmail.
    settings_store.put(db, "mailbox", {"email_address": "ourfreight@gmail.com"})
    assert customers.resolve(db, email="ourfreight@gmail.com") is None
    assert customers.resolve(db, email="buyer@gmail.com") is not None


@pytest.mark.parametrize(
    ("domain", "name"),
    [("al-noor.com.sa", "Al Noor"), ("msc.com", "MSC"), ("mail.acme.com", "Acme"), ("big_box.co.uk", "Big Box")],
)
def test_company_name_from_domain(domain, name):
    assert customers.name_from_domain(domain) == name


def test_create_edit_and_list(client, db):
    made = client.post(f"{API}/customers", json={"name": "Acme", "email": "Ann@Acme.com"}).json()
    assert (made["email"], made["domain"], made["win_rate_pct"]) == ("ann@acme.com", "acme.com", None)
    r = client.post(f"{API}/customers", json={"name": "Again", "email": "ann@acme.com"})
    assert r.status_code == 409 and "Acme" in r.json()["detail"]
    url = f"{API}/customers/{made['id']}"
    assert client.patch(url, json={"domain": "gmail.com"}).status_code == 400
    assert client.patch(url, json={"name": None}).status_code == 400
    out = client.patch(url, json={"domain": "https://www.acme.io/about", "default_markup_pct": 22}).json()
    assert (out["domain"], out["default_markup_pct"], out["email"]) == ("acme.io", 22, "ann@acme.com")
    assert client.get(f"{API}/customers", params={"q": "acm"}).json()["total"] == 1
    assert client.get(f"{API}/customers", params={"q": "%"}).json()["total"] == 0
    assert client.get(f"{API}/customers/999").status_code == 404


def test_numbers(client, db):
    quote = new_quote(client)
    customer_id = quote["customer"]["id"]
    for n, (stage, currency, total) in enumerate(
        [("won", "USD", 1000), ("won", "AED", 1000), ("won", "JPY", 5000), ("lost", "USD", 9), ("new", "USD", None)]
    ):
        db.add(
            Quote(
                ref=f"X-{n}", stage=stage, sell_currency=currency, sell_total=total, customer_id=customer_id, items=[]
            )
        )
    db.add(Shipment(ref="S-1", customer_id=customer_id, status="in_transit"))
    db.add(Shipment(ref="S-2", customer_id=customer_id, status="delivered"))
    db.commit()
    (row,) = client.get(f"{API}/customers").json()["items"]
    assert (row["quotes"], row["won"], row["win_rate_pct"], row["active_shipments"]) == (6, 3, 75, 1)
    assert row["revenue_base"] == 1272.3  # the yen quote has no exchange rate, so it is left out
    out = client.get(f"{API}/customers/{customer_id}").json()
    assert len(out["recent_quotes"]) == 6 and len(out["recent_shipments"]) == 2


def test_a_customers_own_markup_reaches_the_quote(client):
    quote = new_quote(client)
    assert quote["default_markup_pct"] == 15
    client.patch(f"{API}/customers/{quote['customer']['id']}", json={"default_markup_pct": 0})
    assert client.get(f"{API}/quotes/{quote['id']}").json()["default_markup_pct"] == 0
