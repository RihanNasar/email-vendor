"""WhatsApp as an inbox, against a stand-in for Meta's Graph API."""

import hashlib
import hmac
import json
import re
import time
from datetime import UTC, timedelta

import pytest

from app.ai import client as ai
from app.core import outbound, tenancy
from app.core.db import utcnow
from app.domain import channels, outbox
from app.domain import models as m
from app.domain.events import SYSTEM
from app.mail import sender
from app.services import customers, partners, quotes, whatsapp
from tests import ops

OMAR, TRUCKER = "971501234567", "971559876543"
SETUP = {
    "kind": "whatsapp_inbox", "name": "Desk", "phone_number_id": "100200300", "token": "secret-token",
    "app_secret": "app-secret",
}  # fmt: skip


class Meta:
    def __init__(self):
        self.sent: list[dict] = []
        self.files: dict[str, tuple[str, bytes]] = {}
        self.uploads: list[bytes] = []
        self.answers: list = []
        self.media_host = "https://lookaside.fbsbx.com"
        self.asked: list[tuple[str, str]] = []

    def __call__(self, method, url, *, headers=None, content=None, limit=None, **_):
        self.asked.append((url, (headers or {}).get("Authorization", "")))
        if self.answers:
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        def ok(body):
            return outbound.Answer(200, {}, body if isinstance(body, bytes) else json.dumps(body).encode())

        path = re.sub(r"https://graph\.facebook\.com/v[\d.]+/", "", url)
        if path == "100200300/messages":
            self.sent.append(json.loads(content))
            return ok({"messages": [{"id": f"wamid.OUT{len(self.sent)}"}]})
        if path == "100200300/media":
            self.uploads.append(content)
            return ok({"id": f"up{len(self.uploads)}"})
        if path.startswith("100200300?"):
            return ok({"display_phone_number": "+971 4 555 0000", "verified_name": "Fortune Freight"})
        if path in self.files:
            return ok({"url": f"{self.media_host}/{path}", "mime_type": self.files[path][0]})
        if url.startswith("https://lookaside.fbsbx.com/"):
            return ok(self.files[url.rsplit("/", 1)[-1]][1])
        return outbound.Answer(404, {}, b"{}")


@pytest.fixture
def meta(monkeypatch):
    fake = Meta()
    monkeypatch.setattr(outbound, "request", fake)
    return fake


@pytest.fixture
def desk(client, meta, db):
    made = client.post("/api/v1/connections", json=SETUP)
    assert made.status_code == 200, made.text
    return made.json()


COUNT = [0]


def note(text=None, *, who=OMAR, ref=None, ago=60, name="Omar Hassan", **kind):
    """One message as Meta sends it."""
    COUNT[0] += 1
    at = (utcnow() - timedelta(seconds=ago)).replace(tzinfo=UTC)
    message = {"from": who, "id": ref or f"wamid.IN{COUNT[0]}", "timestamp": str(int(at.timestamp()))}
    message |= {"type": "text", "text": {"body": text}} if not kind else kind
    return {"messages": [message], "contacts": [{"wa_id": who, "profile": {"name": name}}]}


def post(anon, desk, value, *, secret="app-secret", number="100200300"):
    about = {"metadata": {"phone_number_id": number, "display_phone_number": "97145550000"}}
    body = json.dumps({"entry": [{"changes": [{"value": about | value, "field": "messages"}]}]}).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return anon.post(desk["hook_path"], content=body, headers={"X-Hub-Signature-256": signature})


def quiet(db, *, read=True):
    """Time passes, and the worker comes by."""
    if read:
        for row in db.query(m.Incoming):
            row.created_at -= timedelta(seconds=whatsapp.QUIET_SECONDS + 1)
        db.commit()
    with tenancy.scope(1):
        whatsapp.take_in(db)
    db.expire_all()


def test_meta_can_check_the_address(anon, desk):
    ask = {"hub.mode": "subscribe", "hub.verify_token": desk["verify_token"], "hub.challenge": "12345"}
    assert anon.get(desk["hook_path"], params=ask).text == "12345"
    assert anon.get(desk["hook_path"], params=ask | {"hub.verify_token": "x"}).status_code == 403
    assert anon.get(desk["hook_path"][:-1] + "~", params=ask).status_code == 403


def test_only_meta_can_deliver(anon, client, desk, db):
    assert post(anon, desk, note("hello"), secret="guess").status_code == 403
    assert anon.post(desk["hook_path"], content=b"{}").status_code == 403
    assert anon.post("/api/v1/whatsapp/1-wrong", content=b"{}").status_code == 404
    assert post(anon, desk, note("for another number"), number="999").status_code == 200
    assert db.query(m.Incoming).count() == 0
    # While it is switched off they keep trying, so nothing is lost.
    client.patch(f"/api/v1/connections/{desk['id']}", json={"active": False})
    assert post(anon, desk, note("hello")).status_code == 404
    text = client.get("/api/v1/connections").text
    assert "secret-token" not in text and "app-secret" not in text


def test_a_request_in_pieces_becomes_one_quote(anon, client, desk, db):
    first = note("Hi")
    for _ in range(2):  # they repeat themselves
        assert post(anon, desk, first).status_code == 200
    for text in (
        "Need a rate please",
        "1 x 40HC from Shanghai to Jeddah, FOB",
        "furniture, 12000 kg, ready 5 February",
    ):
        post(anon, desk, note(text, ago=30))
    quiet(db, read=False)
    thread = db.query(m.Thread).one()
    assert [x.body_text for x in thread.messages][0] == "Hi" and len(thread.messages) == 4
    assert thread.channel == "whatsapp" and thread.needs_reply and db.query(m.Quote).count() == 0
    quiet(db)
    quote = db.query(m.Quote).one()
    assert (quote.origin, quote.destination, quote.weight_kg) == ("Shanghai", "Jeddah", 12000)
    assert (quote.customer.name, quote.customer.phone, quote.customer.email) == ("Omar Hassan", f"+{OMAR}", None)
    out = client.get(f"/api/v1/threads/{thread.id}").json()
    assert out["channel"] == "whatsapp" and out["whatsapp_until"]
    # A second person without a company address is not the same customer.
    post(anon, desk, note("Rate for 1 x 20GP Shanghai to Dammam?", who="966500000001", name="Lina"))
    quiet(db)
    assert db.query(m.Customer).count() == 2


def test_answering(anon, client, desk, meta, db):
    post(anon, desk, note("Can you ship from Shanghai to Jeddah?"))
    quiet(db)
    thread = db.query(m.Thread).one()
    sent = client.post(f"/api/v1/threads/{thread.id}/reply", json={"body": "Yes we can.\nWhat is it?"})
    assert sent.status_code == 200, sent.text
    assert sent.json()["to_emails"] == [channels.whatsapp_address(OMAR)]
    leave(db)
    assert meta.sent[-1]["to"] == OMAR and meta.sent[-1]["text"]["body"] == "Yes we can.\nWhat is it?"
    db.expire_all()
    message = thread.messages[-1]
    assert (message.direction, message.message_ref) == ("out", "wamid.OUT1")
    assert message.from_email == channels.whatsapp_address("97145550000")
    assert thread.state == "waiting"


def leave(db):
    for item in db.query(m.OutboxItem).filter_by(status="scheduled"):
        item.send_at = utcnow() - timedelta(seconds=1)
    db.commit()
    count = sender.deliver_due(db)
    db.expire_all()
    return count


def test_after_a_day_only_a_template(anon, client, desk, meta, db):
    post(anon, desk, note("Hello", ago=25 * 3600))
    quiet(db)
    thread = db.query(m.Thread).one()
    client.post(f"/api/v1/threads/{thread.id}/reply", json={"body": "Your cargo\narrived"})
    leave(db)
    item = db.query(m.OutboxItem).filter_by(author="user").one()
    assert item.status == "failed" and "24 hours" in item.error and not meta.sent
    client.patch(f"/api/v1/connections/{desk['id']}", json={"template": "note_from_us", "language": "en"})
    client.post(f"/api/v1/outbox/{item.id}/approve")
    leave(db)
    template = meta.sent[0]["template"]
    assert template["name"] == "note_from_us"
    assert template["components"][0]["parameters"][0]["text"] == "Your cargo arrived"  # no line breaks there


def test_the_link_survives_a_long_text():
    text = whatsapp._one_line("word " * 400 + "\nAnswer here: https://app.example/p/rate/abc")
    assert len(text) <= whatsapp.MAX_IN_TEMPLATE and text.endswith("https://app.example/p/rate/abc")


@pytest.mark.parametrize(
    "answer, says",
    [
        (outbound.Unreachable("slow"), "may have been sent"),
        (outbound.Answer(400, {}, b'{"error": {"code": 131026, "message": "x"}}'), "may not be on WhatsApp"),
        (outbound.Answer(401, {}, b'{"error": {"code": 190, "message": "x"}}'), "run out"),
    ],
)
def test_when_it_does_not_leave(anon, client, desk, meta, db, answer, says):
    post(anon, desk, note("Hello"))
    quiet(db)
    thread = db.query(m.Thread).one()
    client.post(f"/api/v1/threads/{thread.id}/reply", json={"body": "Hi"})
    meta.answers.append(answer)
    leave(db)
    item = db.query(m.OutboxItem).filter_by(author="user").one()
    assert item.status == "failed" and says in item.error
    assert leave(db) == 0


def test_they_say_later_that_it_did_not_arrive(anon, client, desk, db):
    post(anon, desk, note("Hello"))
    quiet(db)
    thread = db.query(m.Thread).one()
    client.post(f"/api/v1/threads/{thread.id}/reply", json={"body": "Hi"})
    leave(db)
    ref = db.query(m.Message).filter_by(direction="out").one().message_ref
    failed = {"id": ref, "status": "failed", "errors": [{"code": 131049, "title": "x"}]}
    post(anon, desk, {"statuses": [{"id": ref, "status": "delivered"}, failed]})
    quiet(db)
    item = db.query(m.OutboxItem).filter_by(author="user").one()
    assert item.status == "failed" and "held this back" in item.error
    assert thread.state == "open" and thread.unread


def test_files_and_voice(anon, desk, meta, db, monkeypatch):
    monkeypatch.setattr(ai, "transcribe", lambda db, data, name: "Need a truck from Jebel Ali to Riyadh")
    meta.files = {"d1": ("application/pdf", b"%PDF-1.4 x"), "v1": ("audio/ogg", b"OggS voice")}
    post(anon, desk, note(type="document", document={"id": "d1", "filename": "packing list.pdf", "caption": "See"}))
    voice = {"id": "v1", "mime_type": "audio/ogg; codecs=opus", "voice": True}
    post(anon, desk, note(type="audio", audio=voice))
    quiet(db, read=False)
    said = db.query(m.Message).order_by(m.Message.id).all()
    assert [x.body_text for x in said] == ["See", "Voice message: Need a truck from Jebel Ali to Riyadh"]
    assert [(f.filename, f.data[:4]) for x in said for f in x.files] == [
        ("packing list.pdf", b"%PDF"), ("Voice message from WhatsApp.ogg", b"OggS"),
    ]  # fmt: skip


def test_the_key_only_goes_to_meta(anon, desk, meta, db):
    meta.files, meta.media_host = {"d1": ("application/pdf", b"x")}, "https://evil.example"
    post(anon, desk, note(type="document", document={"id": "d1", "filename": "a.pdf"}))
    for _ in range(whatsapp.MAX_TRIES):
        quiet(db)
        for row in db.query(m.Incoming):
            row.next_try_at = None
        db.commit()
    assert not any("evil" in url for url, _ in meta.asked)
    assert "could not be fetched" in db.query(m.Message).one().body_text  # still there for a person


def test_a_busy_moment_is_tried_again(anon, desk, meta, db):
    meta.files = {"d1": ("application/pdf", b"%PDF-1.4 x")}
    post(anon, desk, note(type="document", document={"id": "d1", "filename": "a.pdf"}))
    meta.answers.append(outbound.Unreachable("busy"))
    quiet(db)
    row = db.query(m.Incoming).one()
    assert (row.status, row.attempts, db.query(m.Message).count()) == ("pending", 1, 0) and row.next_try_at > utcnow()
    row.next_try_at = None
    db.commit()
    quiet(db)
    assert db.query(m.File).one().filename == "a.pdf"


def test_what_needs_no_place(anon, desk, db):
    post(anon, desk, note(type="reaction", reaction={"emoji": "ok"}))
    post(anon, desk, note(type="location", location={"name": "Gate 4", "latitude": 25.0, "longitude": 55.1}))
    post(anon, desk, note(type="something_new", something_new={}))
    quiet(db)
    texts = [x.body_text for x in db.query(m.Message).order_by(m.Message.id)]
    assert texts[0].startswith("Location: Gate 4") and "Look in WhatsApp" in texts[1] and len(texts) == 2


def test_written_on_the_phone(anon, desk, db):
    post(anon, desk, note("Hello"))
    quiet(db)
    echo = {"from": "97145550000", "to": OMAR, "id": "wamid.E1", "type": "text", "text": {"body": "Calling you now"}}
    echo["timestamp"] = str(int(time.time()))
    post(anon, desk, {"message_echoes": [echo]})
    quiet(db)
    thread = db.query(m.Thread).one()
    assert thread.messages[-1].direction == "out" and not thread.needs_reply


@pytest.fixture
def trucker(db):
    return ops.partner(db, "Desert Trucks", kind="trucker", phone="+971 55 987 6543", write_to="whatsapp")


def ask(db, owner, partner, **kw):
    fields = {"origin": "Jebel Ali", "destination": "Riyadh", "mode": "road", "commodity": "Tiles"} | kw
    quote = quotes.create_quote(
        db, fields=fields, meta={}, contact_name="Sara", contact_email="s@c.example", actor=SYSTEM
    )
    quotes.request_rates(db, quote, [partner.id], user=owner)
    db.commit()
    return quote


def test_a_vendor_answers_a_rate_request_on_whatsapp(anon, client, desk, meta, db, owner, trucker):
    client.patch(f"/api/v1/connections/{desk['id']}", json={"template": "note_from_us", "language": "en"})
    quote = ask(db, owner, trucker)
    assert leave(db) == 1
    assert meta.sent[0]["to"] == TRUCKER and "/p/rate/" in json.dumps(meta.sent[0])
    post(anon, desk, note("USD 850 all in, 2 days transit", who=TRUCKER, name="Ali"))
    quiet(db)
    offer = db.query(m.Offer).one()
    assert (offer.quote_id, offer.total, offer.needs_review) == (quote.id, 850, True)
    assert db.query(m.Thread).filter(m.Thread.partner_id == trucker.id).count() == 1
    # More talk does not make a second offer.
    post(anon, desk, note("ok thanks", who=TRUCKER, name="Ali", ago=1))
    quiet(db)
    assert db.query(m.Offer).count() == 1


def test_a_price_is_never_put_on_the_wrong_request(anon, client, desk, db, owner, trucker):
    client.patch(f"/api/v1/connections/{desk['id']}", json={"template": "note_from_us", "language": "en"})
    first, second = ask(db, owner, trucker), ask(db, owner, trucker, destination="Dammam")
    leave(db)
    post(anon, desk, note("USD 850 all in", who=TRUCKER, name="Ali"))
    quiet(db)
    assert db.query(m.Offer).count() == 0
    answered = db.query(m.RateRequest).filter_by(quote_id=first.id).one().message_ref
    held = note("USD 700 all in", who=TRUCKER, name="Ali", ago=5)
    held["messages"][0]["context"] = {"id": answered}
    post(anon, desk, held)
    quiet(db)
    assert db.query(m.Offer).one().quote_id == first.id
    post(anon, desk, note(f"{second.ref}: USD 900 all in", who=TRUCKER, name="Ali", ago=2))
    quiet(db)
    assert {(o.quote_id, o.total) for o in db.query(m.Offer)} == {(first.id, 700), (second.id, 900)}


def test_where_is_my_cargo(anon, desk, db):
    sara = ops.customer(db, phone="00971 50 123 4567")
    job = ops.shipment(db, customer=sara, contact_email=sara.email)
    ops.shipment(db, customer=ops.customer(db, "Other", "o@other.example"))
    post(anon, desk, note("Any update on my shipment?"))
    quiet(db)
    item = db.query(m.OutboxItem).one()
    assert (item.kind, item.shipment_id, item.status) == ("status_update", job.id, "pending")
    assert item.to_emails == [channels.whatsapp_address(OMAR)]


def test_a_finished_matter_does_not_swallow_the_next(anon, desk, db):
    post(anon, desk, note("Need a rate, 1 x 40HC Shanghai to Jeddah"))
    quiet(db)
    thread = db.query(m.Thread).one()
    thread.quote.stage, thread.last_message_at = "won", utcnow() - timedelta(days=3)
    db.commit()
    post(anon, desk, note("Now also 1 x 20GP Ningbo to Dammam please, rate?"))
    quiet(db)
    assert db.query(m.Thread).count() == 2 and db.query(m.Quote).count() == 2


def test_changed_bank_details(anon, desk, db, trucker):
    post(anon, desk, note("Our bank account has changed, please pay the invoice to the new account", who=TRUCKER))
    quiet(db)
    assert db.query(m.Thread).one().warnings[0]["kind"] == "bank_change"


def test_numbers():
    assert channels.digits("+971 (0)50 123-4567") == channels.digits("00971501234567") == OMAR
    assert channels.digits("050 123 4567") is None and channels.digits("x") is None  # whose country?
    assert channels.number_in("someone@example.com") is None
    assert customers.company_domain(channels.whatsapp_address(OMAR)) is None


def test_two_with_the_same_number_are_not_guessed(db):
    for name in ("One", "Two"):
        ops.partner(db, name, phone=f"+{TRUCKER}")
    assert partners.find_by_email(db, channels.whatsapp_address(TRUCKER)) is None


def test_whatsapp_and_email_do_not_mix(client, db, owner):
    both = [channels.whatsapp_address(OMAR), "omar@acme.com"]
    body = {"to": both, "subject": "x", "body": "y"}
    assert client.post("/api/v1/mail/compose", json=body).status_code == 400
    item = outbox.queue(db, author="user", kind="reply", title="t", to=both[1:], subject="s", body="b", user=owner)
    item.status = "pending"
    db.commit()
    assert client.patch(f"/api/v1/outbox/{item.id}", json={"cc": both[:1]}).status_code == 400


def test_a_vendor_on_whatsapp_needs_a_full_number(client):
    body = {"company": "A", "email": "a@a.example", "write_to": "whatsapp", "phone": "050 1234567"}
    assert client.post("/api/v1/partners", json=body).status_code == 400
    made = client.post("/api/v1/partners", json=body | {"phone": "+971501234567"})
    assert made.status_code == 200, made.text
    where = f"/api/v1/partners/{made.json()['id']}"
    assert client.patch(where, json={"phone": None}).status_code == 400
    assert client.patch(where, json={"phone": None, "write_to": "email"}).status_code == 200


def test_trying_it_out(client, desk):
    said = client.post(f"/api/v1/connections/{desk['id']}/test").json()
    assert said["ok"] and "Fortune Freight" in said["message"] and "Nothing has come in yet" in said["message"]


def test_a_trucker_with_only_a_phone(client):
    body = {"company": "One Truck", "write_to": "whatsapp", "phone": f"+{TRUCKER}"}
    made = client.post("/api/v1/partners", json=body)
    assert made.status_code == 200, made.text
    assert made.json()["email"] == channels.whatsapp_address(TRUCKER)
    where = f"/api/v1/partners/{made.json()['id']}"
    moved = client.patch(where, json={"phone": f"+{OMAR}"}).json()
    assert moved["email"] == channels.whatsapp_address(OMAR)
    assert client.post("/api/v1/partners", json={"company": "Nobody"}).status_code == 400


def test_a_chat_is_not_signed(anon, client, desk, db):
    post(anon, desk, note("Where is it?"))
    quiet(db)
    thread = db.query(m.Thread).one()
    draft = client.post(f"/api/v1/threads/{thread.id}/draft", json={"instruction": "It arrives on Monday"}).json()
    assert draft["body"].endswith("It arrives on Monday")
