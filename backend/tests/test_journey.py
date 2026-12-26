"""One job from the first email to the disputed invoice, for two companies at the same time.

Only the outside world is played: customers and vendors use real IMAP, SMTP and the public links. The worker, the
agents and the API are the real ones, and there is no AI key, so this is also what works without one."""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from email import message_from_bytes, policy

import pytest
from fastapi.testclient import TestClient

from app import worker as worker_module
from app.automation import quoting
from app.core.config import settings
from app.core.db import utcnow
from app.main import app
from app.worker import Worker
from tests.mail_servers import PASSWORD, imap_server, make_mail, smtp_server

API = "/api/v1"
VENDORS = {"Gulf Line": "rates@gulfline.example", "Orient Sea": "desk@orientsea.example"}
CUSTOMER = "sara@najdhome.example"


def until(get, seconds=25):
    """The first true answer. Fails by raising what was seen last."""
    end, seen = time.monotonic() + seconds, None
    while time.monotonic() < end:
        if seen := get():
            return seen
        time.sleep(0.1)
    raise AssertionError(f"Nothing after {seconds} seconds")


class Company:
    """A client company, its mailbox, and what the outside world does with it."""

    def __init__(self, name, address, session, box, out, ports):
        self.name, self.address, self.box, self.out = name, address, box, out
        self.http = TestClient(app)
        self.http.headers["Authorization"] = f"Bearer {session['token']}"
        self.outside = TestClient(app)
        imap, smtp = ports
        servers = {"imap_server": "localhost", "imap_port": imap, "smtp_server": "localhost", "smtp_port": smtp}
        self.put("/settings/mailbox", {"email_address": address, "password": PASSWORD, **servers})
        company = self.get("/settings/company")
        self.put("/settings/company", {**company, "undo_seconds": 0, "default_markup_pct": 10})
        for vendor, email in VENDORS.items():
            lanes = [{"origin": "Shanghai", "destination": "Jeddah"}]
            body = {"company": vendor, "email": email, "kind": "carrier", "modes": ["sea"], "lanes": lanes}
            self.post("/partners", body)

    def _call(self, method, path, body=None):
        answer = self.http.request(method, API + path, json=body)
        assert answer.status_code == 200, (self.name, method, path, answer.text)
        return answer.json()

    def get(self, path):
        return self._call("GET", path)

    def post(self, path, body=None):
        return self._call("POST", path, body)

    def put(self, path, body):
        return self._call("PUT", path, body)

    def public(self, path, body):
        answer = self.outside.post(f"{API}/public{path}", json=body)
        assert answer.status_code == 200, (self.name, path, answer.text)
        return answer.json()

    def drafts(self, kind, count=1):
        def look():
            found = [i for i in self.get("/outbox?status=pending")["items"] if i["kind"] == kind]
            return found if len(found) >= count else None

        return until(look)

    def approve(self, draft):
        self.post(f"/outbox/{draft['id']}/approve")

    def received(self, address, containing):
        """The mail that arrived at an address outside, once it has."""

        def look():
            for to, raw in list(self.out.mails):
                mail = message_from_bytes(raw, policy=policy.default)
                text = mail.get_body(("plain",)).get_content()
                if to == [address] and containing in text:
                    return mail, text
            return None

        return until(look)

    # --- The job ---

    def run(self, price):
        ready = (utcnow() + timedelta(days=14)).strftime("%d %B %Y")
        text = (
            "Hi,\n\nPlease quote 1x40HC of sofas from Shanghai to Jeddah, FOB, by sea.\n"
            f"Total weight 9400 kg. Cargo ready {ready}.\n\nRegards,\nSara"
        )
        self.box.add(make_mail(f"Sara Al-Harbi <{CUSTOMER}>", "Quote please", text, to=self.address, ref="<rfq@najd>"))

        # The rate buyer writes to both vendors, and nothing leaves before a person agrees.
        drafts = self.drafts("rate_request", 2)
        assert not self.out.mails
        for draft in drafts:
            self.approve(draft)

        # One vendor uses the link, the other answers by email.
        _, asked = self.received(VENDORS["Gulf Line"], "/p/rate/")
        token = re.search(r"/p/rate/([\w-]+)", asked)[1]
        lines = [{"label": "Ocean freight", "amount": price}]
        self.public(f"/rate/{token}/offer", {"currency": "USD", "lines": lines, "transit_days": 24})
        mail, _ = self.received(VENDORS["Orient Sea"], "/p/rate/")
        reply = f"Hello,\n\nOur rate is USD {price + 400} all in per 40HC, transit time 30 days.\n\nChen"
        subject = "Re: " + mail["Subject"]
        self.box.add(
            make_mail(
                f"Chen <{VENDORS['Orient Sea']}>", subject, reply, to=self.address, ref="<offer@orient>",
                reply_to=mail["Message-ID"],
            )
        )  # fmt: skip

        def both_offers():
            quote = self.get(f"/quotes/{drafts[0]['quote']['id']}")
            return quote if len(quote["offers"]) == 2 else None

        quote = until(both_offers)
        by_mail = next(o for o in quote["offers"] if o["source"] == "email")
        assert (by_mail["total"], by_mail["needs_review"]) == (price + 400, True)
        self._call("PATCH", f"/quotes/{quote['id']}/offers/{by_mail['id']}", {})  # a person looked at it

        # The price builder takes the better offer and adds the markup.
        (draft,) = self.drafts("quote")
        assert self.get(f"/quotes/{quote['id']}")["sell_total"] == pytest.approx(price * 1.1)
        self.approve(draft)
        _, offered = self.received(CUSTOMER, "/p/quote/")
        assert "Gulf Line" not in offered and f"{price:,.0f}" not in offered  # neither the vendor nor our cost
        token = re.search(r"/p/quote/([\w-]+)", offered)[1]
        # The mail is out a moment before the books say so, and this customer clicks faster than any person could.
        until(lambda: self.get(f"/quotes/{quote['id']}")["sent_at"])
        answer = self.public(f"/quote/{token}/decision", {"decision": "accept"})
        assert (answer["status"], answer["total"]) == ("accepted", pytest.approx(price * 1.1))

        # It became a shipment. The vendor bills more than agreed, and that is noticed.
        (shipment,) = self.get("/shipments")["items"]
        assert shipment["partner"]["company"] == "Gulf Line"
        partner = self.get(f"/partners/{shipment['partner']['id']}")
        hub = partner["portal_url"].rsplit("/", 1)[1]
        lines = [*lines, {"label": "Congestion surcharge", "amount": 175}]
        body = {"number": "GL-1", "shipment_id": shipment["id"], "currency": "USD", "lines": lines}
        self.public(f"/hub/{hub}/invoices", body)
        (dispute,) = self.drafts("invoice_dispute")
        assert "175" in dispute["body"]


def test_from_the_first_email_to_the_disputed_invoice_for_two_companies_at_once(anon, client, db, owner, monkeypatch):
    monkeypatch.setattr(quoting, "SETTLE", timedelta(0))
    monkeypatch.setattr(worker_module, "AGENTS_EVERY", 0.5)
    monkeypatch.setattr(worker_module, "SEND_EVERY", 0.3)
    monkeypatch.setattr(settings, "email_check_interval", 1)
    owner.platform_admin = True
    db.commit()
    new = {"name": "Rival Freight", "owner_name": "Mia", "owner_login": "mia@rival.example"}
    made = client.post(f"{API}/platform/workspaces", json={**new, "owner_password": "a first password"})
    assert made.status_code == 200, made.text
    first = {"login": new["owner_login"], "password": "a first password"}
    anon.headers["Authorization"] = f"Bearer {anon.post(f'{API}/auth/login', json=first).json()['token']}"
    change = {"current_password": first["password"], "new_password": "a better password"}
    rival = anon.post(f"{API}/auth/password", json=change).json()
    ours = {"token": client.headers["Authorization"].removeprefix("Bearer ")}

    with imap_server() as (box1, imap1), smtp_server() as (out1, smtp1), imap_server() as (box2, imap2):
        with smtp_server() as (out2, smtp2):
            one = Company("ours", "us@purser.example", ours, box1, out1, (imap1, smtp1))
            two = Company("rival", "us@rival.example", rival, box2, out2, (imap2, smtp2))
            worker = Worker()
            worker.start()
            try:
                with ThreadPoolExecutor(2) as pool:
                    for job in [pool.submit(one.run, 2000), pool.submit(two.run, 3000)]:
                        job.result()
            finally:
                worker.stop()

    # The same customer and vendors deal with both, and neither company sees anything of the other.
    for company, other, price in ((one, two, 2200), (two, one, 3300)):
        assert [q["sell_total"] for q in company.get("/quotes")["items"]] == [pytest.approx(price)]
        senders = {message_from_bytes(raw)["From"] for _, raw in company.out.mails}
        assert len(company.out.mails) == 3 and all(company.address in x and other.address not in x for x in senders)
        assert len(company.get("/partners")["items"]) == 2
