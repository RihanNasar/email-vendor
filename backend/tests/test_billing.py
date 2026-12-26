import hashlib
import hmac
import json
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from app import worker
from app.automation import config as agent_config
from app.core import tenancy
from app.core.config import settings
from app.core.db import utcnow
from app.domain import models as m
from app.domain import outbox, plans
from app.services import billing, carriers, rates
from tests import ops
from tests.conftest import make_user, sign_in
from tests.test_rates import SEA, job, sheet

API = "/api/v1"
SECRET = "whsec_test"


class FakeStripe:
    """Behaves like the parts of Stripe we use, and remembers what it was asked."""

    def __init__(self):
        self.calls, self.prices, self.subs, self.customers = [], [], [], 0

    def __call__(self, method, path, data=None, *, once=None):
        self.calls.append((method, path, data or {}))
        if path == "/customers":
            self.customers += 1
            return {"id": f"cus_{self.customers}"}
        if path == "/prices" and method == "GET":
            return {"data": [p for p in self.prices if p["lookup_key"] in data["lookup_keys"]]}
        if path == "/prices":
            for p in self.prices:
                if p["lookup_key"] == data["lookup_key"]:
                    p["lookup_key"] = None
            self.prices.append({**data, "id": f"price_{len(self.prices) + 1}"})
            return self.prices[-1]
        if path == "/checkout/sessions":
            return {"url": "https://checkout.stripe.example/pay"}
        if path == "/billing_portal/sessions":
            return {"url": "https://billing.stripe.example/me"}
        if path == "/subscriptions":
            return {"data": [x for x in self.subs if x["customer"] == data["customer"]]}
        found = next(x for x in self.subs if path == f"/subscriptions/{x['id']}")
        if "items" in data:
            found["items"]["data"][0]["price"] = next(p for p in self.prices if p["id"] == data["items"][0]["price"])
        found["cancel_at_period_end"] = data.get("cancel_at_period_end", found["cancel_at_period_end"])
        return found

    def pays(self, customer, price, status="active", created=1):
        self.subs.append(
            {
                "id": f"sub_{len(self.subs) + 1}", "customer": customer, "status": status, "created": created, "metadata": {},
                "cancel_at_period_end": False, "current_period_end": int(time.time()) + 30 * 86400,
                "items": {"data": [{"id": "si_1", "price": next(p for p in self.prices if p["id"] == price)}]},
            }
        )  # fmt: skip
        return self.subs[-1]


@pytest.fixture
def stripe(monkeypatch):
    fake = FakeStripe()
    monkeypatch.setattr(billing, "stripe", fake)
    monkeypatch.setattr(settings, "stripe_secret_key", "sk_test")
    monkeypatch.setattr(settings, "stripe_webhook_secret", SECRET)
    return fake


def put(db, plan, **kw):
    w = db.get(m.Workspace, 1)
    w.plan = plan
    for k, v in kw.items():
        setattr(w, k, v)
    db.commit()
    return w


def trial(db, days=10):
    return put(db, "trial", trial_ends_at=utcnow() + timedelta(days=days))


def tell(anon, customer, secret=SECRET, at=None):
    body = json.dumps({"data": {"object": {"object": "subscription", "customer": customer}}}).encode()
    at = int(at or time.time())
    sign = hmac.new(secret.encode(), f"{at}.".encode() + body, hashlib.sha256).hexdigest()
    return anon.post(f"{API}/billing/webhook", content=body, headers={"Stripe-Signature": f"t={at},v1={sign}"})


# --- Signing up ----------------------------------------------------------------------------------------

WHO = {"company": "Delta Forwarding", "name": "Mina Farouk", "email": "Mina@Delta.example"}


@pytest.fixture
def site(monkeypatch, anon):
    monkeypatch.setattr(settings, "signup_enabled", True)
    monkeypatch.setattr(settings, "mail_transport", "console")
    return anon


def token_in(link):
    return urlsplit(link).fragment


def test_closed_unless_switched_on(anon, db):
    assert anon.get(f"{API}/public/plans").json()["signup_open"] is False
    assert anon.post(f"{API}/public/signup", json=WHO).status_code == 403


def test_not_open_without_a_way_to_send_the_link(monkeypatch, anon):
    monkeypatch.setattr(settings, "signup_enabled", True)
    monkeypatch.setattr(settings, "mail_transport", "smtp")
    assert anon.get(f"{API}/public/plans").json()["signup_open"] is False


def test_the_link_is_never_shown_in_production(monkeypatch, site):
    monkeypatch.setattr(settings, "app_env", "production")
    assert site.get(f"{API}/public/plans").json()["signup_open"] is False  # console mail does not count there


def test_from_the_website_into_the_app(site, db):
    link = site.post(f"{API}/public/signup", json={**WHO, "plan": "starter", "interval": "year"}).json()["dev_link"]
    with tenancy.everywhere(db):
        assert db.query(m.User).count() == 0 and db.query(m.Workspace).count() == 1  # nothing before it is confirmed
    token = token_in(link)
    assert site.post(f"{API}/public/signup/look", json={"token": token}).json()["email"] == "mina@delta.example"
    done = site.post(f"{API}/public/signup/confirm", json={"token": token, "password": "a good password"}).json()
    assert done["user"]["role"] == "owner" and (done["plan"], done["interval"]) == ("starter", "year")
    me = site.get(f"{API}/me", headers={"Authorization": f"Bearer {done['token']}"}).json()
    assert me["workspace"]["name"] == "Delta Forwarding" and me["workspace"]["id"] != 1
    assert me["plan"]["key"] == "trial" and me["plan"]["trial_days_left"] == 14 and not me["platform_admin"]
    again = site.post(f"{API}/public/signup/confirm", json={"token": token, "password": "another password"})
    assert again.status_code == 409


def test_an_address_with_an_account_gets_the_same_answer(site, db, owner):
    first = site.post(f"{API}/public/signup", json={**WHO, "email": owner.login})
    assert first.status_code == 200 and first.json()["dev_link"].endswith("/sign-in")


def test_links_cannot_be_swapped_or_used_as_a_session(site, db, owner):
    signup_token = token_in(site.post(f"{API}/public/signup", json=WHO).json()["dev_link"])
    reset_token = token_in(site.post(f"{API}/public/password/forgot", json={"email": owner.login}).json()["dev_link"])
    body = {"password": "a good password"}
    assert site.post(f"{API}/public/password/reset", json={**body, "token": signup_token}).status_code == 400
    assert site.post(f"{API}/public/signup/confirm", json={**body, "token": reset_token}).status_code == 400
    for token in (signup_token, reset_token):
        assert site.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_a_new_password_once(site, client, db, owner):
    unknown = site.post(f"{API}/public/password/forgot", json={"email": "nobody@x.example"})
    assert unknown.status_code == 200 and unknown.json() == {"dev_link": None}
    token = token_in(site.post(f"{API}/public/password/forgot", json={"email": owner.login}).json()["dev_link"])
    body = {"token": token, "password": "a brand new one"}
    assert site.post(f"{API}/public/password/reset", json=body).status_code == 200
    assert site.post(f"{API}/public/password/reset", json=body).status_code == 400
    assert client.get(f"{API}/me").status_code == 401  # signed out everywhere
    assert site.post(f"{API}/auth/login", json={"login": owner.login, "password": "a brand new one"}).status_code == 200


def test_cannot_be_used_to_pester_someone(site):
    codes = [site.post(f"{API}/public/signup", json=WHO).status_code for _ in range(8)]
    assert codes[0] == 200 and codes[-1] == 429


# --- Paying -----------------------------------------------------------------------------------------------


def test_from_trial_to_paying(client, anon, db, stripe):
    trial(db)
    out = client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "year"}).json()
    assert out["url"].startswith("https://checkout.stripe.example") and out["billing"]["key"] == "trial"
    session = stripe.calls[-1][2]
    price = stripe.prices[-1]
    assert price["unit_amount"] == plans.PLANS["team"].year * 100 and price["recurring"] == {"interval": "year"}
    assert session["subscription_data"]["trial_end"] > time.time()  # the days they have left stay free
    stripe.pays("cus_1", price["id"], status="trialing")
    assert tell(anon, "cus_1").status_code == 200
    seen = client.get(f"{API}/billing").json()
    assert (seen["key"], seen["interval"], seen["status"], seen["ended"]) == ("team", "year", "trialing", False)


def test_changing_plan_does_not_start_a_second_subscription(client, db, stripe):
    trial(db)
    client.post(f"{API}/billing/plan", json={"plan": "starter", "interval": "month"})
    stripe.pays("cus_1", stripe.prices[-1]["id"])
    client.post(f"{API}/billing/refresh")
    out = client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"}).json()
    assert out["url"] is None and out["billing"]["key"] == "team"
    assert len(stripe.subs) == 1 and stripe.customers == 1
    assert sum(path == "/checkout/sessions" for _, path, _ in stripe.calls) == 1


def test_a_price_change_makes_a_new_price(db, stripe, monkeypatch):
    first = billing._price(plans.PLANS["starter"], "month")
    assert billing._price(plans.PLANS["starter"], "month") == first
    dearer = plans.Plan(**{**plans.PLANS["starter"].__dict__, "month": 199})
    assert billing._price(dearer, "month") != first


def test_cancel_and_change_your_mind(client, db, stripe):
    trial(db)
    client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"})
    stripe.pays("cus_1", stripe.prices[-1]["id"])
    client.post(f"{API}/billing/refresh")
    out = client.post(f"{API}/billing/cancel", json={"cancel": True}).json()
    assert out["cancelled"] and not out["ended"]  # paid until the end of the month
    assert client.post(f"{API}/billing/cancel", json={"cancel": False}).json()["cancelled"] is False


@pytest.mark.parametrize("status,ended", [("past_due", False), ("unpaid", True), ("canceled", True)])
def test_when_the_card_fails(client, anon, db, stripe, status, ended):
    trial(db)
    client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"})
    sub = stripe.pays("cus_1", stripe.prices[-1]["id"])
    tell(anon, "cus_1")
    sub["status"] = status
    tell(anon, "cus_1")
    out = client.get(f"{API}/billing").json()
    assert out["ended"] is ended and out["payment_failed"] is (status != "canceled")


def test_an_abandoned_payment_does_not_end_the_trial(client, anon, db, stripe):
    trial(db)
    client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"})
    stripe.pays("cus_1", stripe.prices[-1]["id"], status="incomplete_expired")
    tell(anon, "cus_1")
    assert client.get(f"{API}/billing").json()["key"] == "trial"


def test_only_stripe_is_believed(client, anon, db, stripe):
    trial(db)
    client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"})
    stripe.pays("cus_1", stripe.prices[-1]["id"])
    assert tell(anon, "cus_1", secret="guess").status_code == 400
    assert tell(anon, "cus_1", at=time.time() - 3600).status_code == 400
    assert anon.post(f"{API}/billing/webhook", content=b"{}").status_code == 400
    assert client.get(f"{API}/billing").json()["key"] == "trial"
    assert tell(anon, "cus_somebody_else").status_code == 200


def test_who_may_buy_and_what_without_a_payment_service(client, db):
    trial(db)
    assert client.get(f"{API}/billing").json()["card_payment"] is False
    assert client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"}).status_code == 503
    sales = sign_in(db, make_user(db, "sales", "sales@example.com"))
    assert sales.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"}).status_code == 403


def test_clients_we_set_up_ourselves_are_left_alone(client, db, stripe):
    assert client.get(f"{API}/billing").json()["key"] == "managed"
    assert client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"}).status_code == 409


def test_form_encoding():
    data = {"a": {"b": [1, {"c": True}]}, "d": None}
    pairs = dict(billing._flat(data))
    assert pairs == {"a[b][0]": "1", "a[b][1][c]": "true"} and parse_qs("a[b][0]=1") == {"a[b][0]": ["1"]}


# --- What a plan includes ------------------------------------------------------------------------------------


def test_after_the_trial_they_can_look_but_not_change(client, db):
    ops.partner(db)
    trial(db, days=-1)
    assert client.get(f"{API}/partners").json()["total"] == 1
    refused = client.post(f"{API}/partners", json={"company": "New", "email": "n@x.example", "kind": "carrier"})
    assert refused.status_code == 402 and "still here" in refused.json()["detail"]
    assert client.get(f"{API}/me").json()["plan"]["ended"] is True
    assert (
        client.post(f"{API}/billing/plan", json={"plan": "team", "interval": "month"}).status_code == 503
    )  # not blocked
    assert worker.active_workspaces() == []


@pytest.fixture
def three_people(monkeypatch):
    """No plan we sell has a limit. The rule is kept for one that would."""
    limited = plans.Plan(**{**plans.PLANS["starter"].__dict__, "people": 3})
    monkeypatch.setitem(plans.PLANS, "starter", limited)


def test_no_plan_limits_people(client, db):
    assert all(plans.PLANS[k].people is None for k in ("trial", *plans.FOR_SALE))


def test_people_count_but_colleagues_who_only_look_are_free(client, db, three_people):
    put(db, "starter", subscription_status="active")

    def add(n, role):
        body = {"login": f"p{n}@x.example", "name": "P", "password": "a good password", "role": role}
        return client.post(f"{API}/team", json=body)

    assert [add(n, "sales").status_code for n in range(3)] == [200, 200, 402]
    viewer = add(9, "viewer")
    assert viewer.status_code == 200
    assert client.patch(f"{API}/team/{viewer.json()['id']}", json={"role": "sales"}).status_code == 402
    assert client.get(f"{API}/billing").json()["people"] == 3


def test_a_smaller_plan_has_to_fit(client, db, stripe, three_people):
    trial(db)
    for n in range(4):
        make_user(db, "sales", f"s{n}@x.example")
    out = client.post(f"{API}/billing/plan", json={"plan": "starter", "interval": "month"})
    assert out.status_code == 409 and "you have 5" in out.json()["detail"]


def test_contract_rates_are_a_team_feature(client, db):
    who = ops.partner(db)
    sheet(db, who)
    q = job(db)
    assert rates.find_for_quote(db, q)
    put(db, "starter", subscription_status="active")
    assert rates.find_for_quote(db, q) == []  # kept, but not used
    refused = client.post(f"{API}/partners/{who.id}/rate-sheets", files={"file": ("q.xlsx", SEA)})
    assert refused.status_code == 402 and "Autopilot plan" in refused.json()["detail"]


def test_agents_sending_on_their_own_is_a_team_feature(client, db):
    agent_config.save(db, "document_chaser", mode_="auto")
    who = ops.customer(db)
    put(db, "starter", subscription_status="active")
    mail = {"kind": "document_request", "title": "t", "to": [who.email], "subject": "s", "body": "b"}
    assert outbox.queue(db, author="document_chaser", **mail).status == "pending"
    db.commit()
    assert client.patch(f"{API}/agents/rate_chaser", json={"mode": "auto"}).status_code == 402
    put(db, "team", subscription_status="active")
    assert outbox.queue(db, author="document_chaser", **mail).status == "scheduled"
    db.commit()
    assert client.patch(f"{API}/agents/rate_chaser", json={"mode": "auto"}).status_code == 200


def test_integrations_are_not_in_the_smallest_plan(client, anon, db, monkeypatch):
    key = client.post(f"{API}/api-keys", json={"name": "TMS", "can_write": False}).json()["key"]
    asks = {"Authorization": f"Bearer {key}"}
    hook = {"kind": "webhook", "name": "TMS", "url": "https://tms.example.com/in", "topics": ["shipment.status"]}
    slack = {"kind": "slack", "name": "Desk", "url": "https://hooks.slack.com/services/T0/B0/x", "topics": []}
    put(db, "starter", subscription_status="active")
    refused = client.post(f"{API}/connections", json=hook)
    assert refused.status_code == 402 and "Autopilot plan" in refused.json()["detail"]
    assert client.post(f"{API}/api-keys", json={"name": "More", "can_write": False}).status_code == 402
    assert anon.get(f"{API}/system/shipments", headers=asks).status_code == 402
    assert client.post(f"{API}/connections", json=slack).status_code != 402
    for plan in ("team", "fleet"):
        put(db, plan, subscription_status="active")
        assert anon.get(f"{API}/system/shipments", headers=asks).status_code == 200


def test_what_was_connected_rests_on_the_smallest_plan(db):
    db.add(m.Connection(kind="carrier", name="Line", active=True, topics=[], config={"provider": "maersk"}, failures=0))
    db.commit()
    put(db, "team", subscription_status="active")
    assert len(carriers.lines(db)) == 1
    put(db, "starter", subscription_status="active")
    assert carriers.lines(db) == []
