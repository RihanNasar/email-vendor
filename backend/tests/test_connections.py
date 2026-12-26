"""Telling other systems and chat channels what happened, over a real local HTTP server, and the API for systems."""

import hashlib
import hmac
import json
import socket
import threading
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from app.core import outbound
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import models as m
from app.domain.events import SYSTEM
from app.main import app
from app.services import connections, invoices, shipments
from app.worker import Worker
from tests import ops
from tests.conftest import WORKSPACE, make_user, sign_in
from tests.ops import days
from tests.test_edi import ocean, x12
from tests.test_worker import wait_for

API = "/api/v1"


@pytest.fixture
def other_side(monkeypatch):
    """Their server. .answers is what it says next (the last one repeats), .got what it was sent."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.got.append((self.path, dict(self.headers), body))
            status = server.answers.pop(0) if len(server.answers) > 1 else server.answers[0]
            self.send_response(status)
            self.send_header("Location", "http://127.0.0.1:1/elsewhere")
            self.end_headers()
            self.wfile.write(b'{"error": {"message": "field 7 is wrong"}}' if status >= 400 else b"ok")

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.answers, server.got = [200], []
    server.url = f"http://127.0.0.1:{server.server_port}/hook"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(settings, "allow_private_connections", True)
    yield server
    server.shutdown()
    server.server_close()


def tms(client, url, topics=("shipment.problem", "shipment.dates", "invoice.approved"), **more):
    made = client.post(
        f"{API}/connections", json={"kind": "webhook", "name": "Our TMS", "url": url, "topics": list(topics), **more}
    )
    assert made.status_code == 200, made.text
    return made.json()


def send(db):
    db.expire_all()
    return connections.deliver_due(db)


# --- Telling a system ---------------------------------------------------------------------------------


def test_a_system_hears_what_it_asked_for_and_can_check_who_says_it(client, db, other_side):
    made = tms(client, other_side.url, header_name="X-Gateway-Key", header_value="abc 123")
    job = ops.shipment(db, customer=ops.customer(db), eta=days(9))
    client.patch(
        f"{API}/shipments/{job.id}", json={"eta": str(days(12)), "commodity": "Tiles"}
    )  # commodity: not asked for
    client.patch(f"{API}/shipments/{job.id}", json={"exception": "Box damaged"})
    assert not other_side.got  # nothing waits for the other side inside a click
    assert send(db) == 2
    (_, headers, first), (_, _, second) = other_side.got
    body = json.loads(first)
    assert (body["topic"], body["data"]["to"], body["by"]["type"]) == ("shipment.dates", str(days(12)), "user")
    assert (body["shipment"]["ref"], body["shipment"]["eta"], body["shipment"]["customer"]) == (
        job.ref,
        str(days(12)),
        "Al Noor Trading",
    )
    assert json.loads(second)["shipment"]["problem"] == "Box damaged"
    assert headers["X-Gateway-Key"] == "abc 123" and headers["Purser-Event"] == body["id"]
    at, given = (x.split("=")[1] for x in headers["Purser-Signature"].split(","))
    right = hmac.new(made["signing_secret"].encode(), f"{at}.".encode() + first, hashlib.sha256).hexdigest()
    assert given == right
    assert send(db) == 0


def test_secrets_never_come_back(client, db, other_side):
    made = tms(client, other_side.url + "?key=TOPSECRET", header_name="X-Key", header_value="HUSHHUSH")
    shown = client.get(f"{API}/connections").text
    for secret in ("TOPSECRET", "HUSHHUSH", made["signing_secret"]):
        assert secret not in shown and secret not in db.get(m.Connection, made["id"]).secrets
    again = client.post(f"{API}/connections/{made['id']}/signing-secret").json()["signing_secret"]
    assert again.startswith("whsec_") and again != made["signing_secret"]
    # Pointing it somewhere else must not hand the saved key to whoever is there.
    url = f"{API}/connections/{made['id']}"
    moved = client.patch(url, json={"url": "https://elsewhere.example/hook"})
    assert moved.status_code == 400 and "header" in moved.json()["detail"]
    assert client.patch(url, json={"name": "TMS 2"}).json()["name"] == "TMS 2"


def test_when_the_other_side_is_down_everything_waits_in_order(client, db, other_side):
    made = tms(client, other_side.url)
    job = ops.shipment(db, eta=days(9))
    for n in (10, 11):
        client.patch(f"{API}/shipments/{job.id}", json={"eta": str(days(n))})
    other_side.answers = [503]
    assert send(db) == 0 and len(other_side.got) == 1  # the second is not sent ahead of the first
    row = client.get(f"{API}/connections").json()[0]
    assert row["waiting"] == 2 and "503" in row["last_error"] and row["next_try_at"]
    assert send(db) == 0 and len(other_side.got) == 1  # not before it is time
    other_side.answers = [200]
    db.get(m.Connection, made["id"]).next_try_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert send(db) == 2
    assert [json.loads(b)["data"]["to"] for _, _, b in other_side.got[1:]] == [str(days(10)), str(days(11))]
    row = client.get(f"{API}/connections").json()[0]
    assert (row["waiting"], row["last_error"], row["next_try_at"]) == (0, None, None)


def test_one_message_they_refuse_does_not_hold_up_the_rest(client, db, other_side):
    tms(client, other_side.url)
    job = ops.shipment(db, eta=days(9))
    for n in (10, 11):
        client.patch(f"{API}/shipments/{job.id}", json={"eta": str(days(n))})
    other_side.answers = [422, 200]
    assert send(db) == 1
    row = client.get(f"{API}/connections").json()[0]
    assert (row["failed"], row["waiting"]) == (1, 0)


def test_a_wrong_key_waits_for_somebody_to_put_it_right(client, db, other_side):
    tms(client, other_side.url)
    ops_job = ops.shipment(db, eta=days(9))
    client.patch(f"{API}/shipments/{ops_job.id}", json={"eta": str(days(10))})
    other_side.answers = [401]
    send(db)
    row = client.get(f"{API}/connections").json()[0]
    assert (row["failed"], row["waiting"]) == (0, 1) and "did not accept the key" in row["last_error"]
    other_side.answers = [200]
    client.patch(f"{API}/connections/{row['id']}", json={"header_name": "X-Key", "header_value": "new"})
    assert send(db) == 1  # at once, now that it was changed


def test_nothing_is_written_down_when_the_change_itself_is_undone(client, db, other_side):
    tms(client, other_side.url)
    job = ops.shipment(db)
    shipments.update(db, job, {"exception": "Oops"}, SYSTEM)
    assert db.query(m.Delivery).count() == 1
    db.rollback()
    assert db.query(m.Delivery).count() == 0


def test_switched_off_means_silent(client, db, other_side):
    made = tms(client, other_side.url)
    job = ops.shipment(db)
    client.patch(f"{API}/shipments/{job.id}", json={"exception": "One"})
    client.patch(f"{API}/connections/{made['id']}", json={"active": False})
    client.patch(f"{API}/shipments/{job.id}", json={"exception": "Two"})
    client.patch(f"{API}/connections/{made['id']}", json={"active": True})
    assert send(db) == 0 and not other_side.got
    assert client.delete(f"{API}/connections/{made['id']}").json() == {"ok": True}
    assert client.get(f"{API}/connections").json() == []


def test_the_worker_does_it(client, db, other_side):
    tms(client, other_side.url)
    job = ops.shipment(db)
    client.patch(f"{API}/shipments/{job.id}", json={"exception": "Box damaged"})
    worker = Worker()
    worker._leader.set()
    worker._connect()
    assert wait_for(lambda s: s.query(m.Delivery).filter_by(status="sent").count() == 1)
    worker.stop()


# --- Chat channels ---------------------------------------------------------------------------------------


@pytest.fixture
def sent(monkeypatch):
    calls = []

    def fake(method, url, *, headers=None, content=None, **_):
        calls.append((url, headers, json.loads(content)))
        return outbound.Answer(200, {}, b"ok")

    monkeypatch.setattr(outbound, "request", fake)
    return calls


def test_slack_gets_only_what_needs_a_person(client, db, sent):
    url = "https://hooks.slack.com/services/T0/B0/xyz"
    alerts = [t["key"] for t in client.get(f"{API}/connections/topics").json() if t["alert"]]
    assert (
        client.post(
            f"{API}/connections", json={"kind": "slack", "name": "Ops", "url": url, "topics": alerts}
        ).status_code
        == 200
    )
    who = ops.partner(db)
    job = ops.job(db, who, eta=days(9))
    shipments.update(db, job, {"eta": days(10)}, SYSTEM)  # a day: not worth an alarm
    shipments.update(db, job, {"eta": days(13)}, SYSTEM)
    shipments.update(db, job, {"exception": "Held <!channel> & waiting"}, SYSTEM)
    ops.bill(db, who, [("Ocean freight", 2850), ("THC", 600)], shipment=job)
    ops.bill(db, who, [("Ocean freight", 100)], number="INV-2")  # nothing wrong with it
    db.commit()
    assert send(db) == 3
    texts = [body["text"] for _, _, body in sent]
    assert "ETA moved from" in texts[0] and "Shanghai to Jeddah" in texts[0]
    assert "Held &lt;!channel&gt; &amp; waiting" in texts[1]  # nobody can ping the channel from an email
    assert "over the agreed rate" in texts[2] and "/invoices/1|Open>" in texts[2]


def test_whatsapp_uses_the_approved_template(client, db, sent):
    body = {"kind": "whatsapp", "name": "Night duty", "topics": ["shipment.problem"], "phone_number_id": "1055501234", "token": "EAAG",
            "to_numbers": ["+971501234567"], "template": "shipment_alert", "language": "en"}  # fmt: skip
    assert client.post(f"{API}/connections", json=body).status_code == 200
    shipments.update(db, ops.shipment(db), {"exception": "Driver\nis  sick"}, SYSTEM)
    db.commit()
    assert send(db) == 1
    url, headers, said = sent[0]
    assert url.startswith("https://graph.facebook.com/v") and url.endswith("/1055501234/messages")
    assert headers["Authorization"] == "Bearer EAAG" and said["template"]["name"] == "shipment_alert"
    text = said["template"]["components"][0]["parameters"][0]["text"]
    assert "Driver is sick" in text and "\n" not in text  # WhatsApp refuses line breaks here


def test_an_old_alarm_is_not_sent(client, db, sent):
    client.post(
        f"{API}/connections",
        json={"kind": "slack", "name": "Ops", "url": "https://hooks.slack.com/x", "topics": ["shipment.problem"]},
    )
    shipments.update(db, ops.shipment(db), {"exception": "Late"}, SYSTEM)
    db.query(m.Delivery).update({"created_at": utcnow() - timedelta(days=2)})
    db.commit()
    assert send(db) == 0 and not sent
    assert db.query(m.Delivery).one().status == "skipped"


@pytest.mark.parametrize(
    "body, said",
    [
        ({"kind": "slack", "url": "https://example.com/x", "topics": ["quote.won"]}, "Slack"),
        ({"kind": "webhook", "url": "http://tms.example/x", "topics": ["quote.won"]}, "https://"),
        ({"kind": "webhook", "url": "https://me:pw@tms.example/x", "topics": ["quote.won"]}, "password"),
        ({"kind": "webhook", "url": "https://tms.example/x", "topics": []}, "at least one"),
        ({"kind": "whatsapp", "topics": ["quote.won"]}, "phone number ID"),
        ({"kind": "carrier", "provider": "maersk", "client_secret": "x"}, "client ID"),
        ({"kind": "carrier", "provider": "dcsa", "client_secret": "x"}, "address"),
    ],
)
def test_what_is_missing_is_said(client, body, said):
    answer = client.post(f"{API}/connections", json={"name": "x", **body})
    assert answer.status_code == 400 and said in answer.json()["detail"], answer.text


def test_only_people_who_manage_settings(db):
    ops_person = sign_in(db, make_user(db, "operations", "ops@example.com"))
    for path in ("connections", "api-keys", "connections/topics"):
        assert ops_person.get(f"{API}/{path}").status_code == 403


# --- Not a way into our own network -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1", "fd00::1", "::ffff:10.0.0.1", "64:ff9b::a9fe:a9fe", "100.64.0.1", "0.0.0.0"],
)  # fmt: skip
def test_private_addresses_are_refused_whatever_the_name(monkeypatch, address):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(family, socket.SOCK_STREAM, 6, "", (address, 443))])
    monkeypatch.setattr(outbound.httpx, "Client", lambda **k: pytest.fail("connected"))
    with pytest.raises(outbound.Unreachable, match="not a public address"):
        outbound.request("POST", "https://innocent.example/hook", content=b"{}")


def test_the_call_goes_to_the_address_that_was_checked(monkeypatch):
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
    )
    seen = []

    def answer(request):
        seen.append(request)
        return outbound.httpx.Response(200, content=b"ok")

    real = outbound.httpx.Client
    monkeypatch.setattr(
        outbound.httpx,
        "Client",
        lambda **k: real(
            transport=outbound.httpx.MockTransport(answer), **{x: k[x] for x in ("timeout", "follow_redirects")}
        ),
    )
    outbound.request("GET", "https://tms.example/hook?a=1")
    (request,) = seen
    assert str(request.url) == "https://93.184.216.34/hook?a=1"
    assert request.headers["host"] == "tms.example" and request.extensions["sni_hostname"] == "tms.example"


def test_redirects_are_not_followed(client, db, other_side):
    made = tms(client, other_side.url)
    other_side.answers = [302]
    tried = client.post(f"{API}/connections/{made['id']}/test").json()
    assert tried["ok"] is False and "302" in tried["message"] and len(other_side.got) == 1
    other_side.answers = [200]
    assert client.post(f"{API}/connections/{made['id']}/test").json()["ok"] is True
    assert json.loads(other_side.got[-1][2])["topic"] == "test"


# --- The API for systems ------------------------------------------------------------------------------------


def machine(client, can_write=True):
    made = client.post(f"{API}/api-keys", json={"name": "CargoWise bridge", "can_write": can_write}).json()
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {made['key']}"
    return c, made


JOB = {"external_ref": "CW-77001", "origin": "Shanghai", "destination": "Jeddah", "mode": "sea", "customer_name": "Sara",
       "customer_email": "sara@alnoor.example", "eta": "2030-03-04", "bl_no": "GULF12345"}  # fmt: skip


def test_a_tms_creates_and_updates_a_shipment_once(client, db):
    tms_, _ = machine(client)
    first = tms_.post(f"{API}/system/shipments", json=JOB)
    assert first.status_code == 200, first.text
    again = tms_.post(f"{API}/system/shipments", json=JOB | {"eta": "2030-03-08"}).json()
    assert again["ref"] == first.json()["ref"] and again["eta"] == "2030-03-08"
    assert db.query(m.Shipment).count() == 1
    done = tms_.post(f"{API}/system/shipments/CW-77001/milestones", json={"code": "departed"}).json()
    assert done["status"] == "in_transit"
    held = tms_.patch(f"{API}/system/shipments/{again['ref']}", json={"problem": "Vessel off hire"}).json()
    assert held["problem"] == "Vessel off hire"
    said = [(e.actor_type, e.actor_name) for e in db.query(m.Event).filter_by(verb="exception")]
    assert said == [("system", "CargoWise bridge")]
    assert tms_.get(f"{API}/system/shipments/CW-1").status_code == 404


def test_what_a_key_cannot_do(client, db, anon):
    who = ops.partner(db)
    bill = ops.bill(db, who, [("Freight", 900)])
    writer, _ = machine(client)
    assert writer.post(f"{API}/system/invoices/{bill.id}/paid").status_code == 409  # nobody approved it
    invoices.update(db, bill, {"status": "approved"}, SYSTEM)
    db.commit()
    assert [i["number"] for i in writer.get(f"{API}/system/invoices?status=approved").json()["items"]] == ["INV-1"]
    assert writer.post(f"{API}/system/invoices/{bill.id}/paid").json()["status"] == "paid"
    for path in ("shipments", "quotes", "outbox", "settings/company", "api-keys"):  # the key is no login
        assert writer.get(f"{API}/{path}").status_code == 401, path
    reader, made = machine(client, can_write=False)
    assert reader.get(f"{API}/system/shipments").status_code == 200
    assert reader.post(f"{API}/system/shipments", json=JOB).status_code == 403
    assert (
        made["key"] not in client.get(f"{API}/api-keys").text
        and db.query(m.ApiKey).filter_by(key_hash=made["key"]).count() == 0
    )
    client.delete(f"{API}/api-keys/{made['id']}")
    assert reader.get(f"{API}/system/shipments").status_code == 401
    assert anon.get(f"{API}/system/shipments").status_code == 401


def test_reading_page_by_page_misses_nothing(client, db):
    for _ in range(5):
        ops.shipment(db)
    db.query(m.Shipment).update({"updated_at": utcnow()})  # all at the same moment, the hard case
    db.commit()
    reader, _ = machine(client, can_write=False)
    seen, after = [], None
    for _ in range(4):
        page = reader.get(f"{API}/system/shipments", params={"limit": 2, **({"after": after} if after else {})}).json()
        seen += [x["ref"] for x in page["items"]]
        after = page["next"]
        if not after:
            break
    assert len(seen) == len(set(seen)) == 5
    assert reader.get(f"{API}/system/shipments?after=nonsense").status_code == 400


def test_edi_from_another_system(client, db):
    who = ops.partner(db)
    ops.job(db, who, bl_no="GULF7788123")
    writer, _ = machine(client)
    files = {"file": ("310.edi", x12(ocean(total="300000", thc="115000")))}
    out = writer.post(f"{API}/system/invoices/edi", data={"vendor_email": who.email}, files=files).json()
    assert out["invoices"][0]["differences"] and out["left_out"] == []
    twice = writer.post(f"{API}/system/invoices/edi", data={"vendor_email": who.email}, files=files).json()
    assert twice["invoices"] == [] and "already on file" in twice["left_out"][0]


def test_a_key_opens_one_company_only(client, db):
    ops.shipment(db)
    with SessionLocal() as s:
        rival = m.Workspace(name="Rival")
        s.add(rival)
        s.commit()
        rival_id = rival.id
    theirs = sign_in(db, make_user(db, "owner", "r@example.com", rival_id), rival_id)
    key, _ = machine(theirs)
    assert key.get(f"{API}/system/shipments").json()["items"] == []
    assert rival_id != WORKSPACE
