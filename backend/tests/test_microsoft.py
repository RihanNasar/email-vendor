"""A mailbox at Microsoft, against a stand-in that behaves the way Graph's documentation says."""

import base64
import hashlib
import json
from datetime import timedelta
from email import message_from_bytes, policy
from urllib.parse import parse_qs, unquote, urlsplit

import httpx
import pytest

from app.api.settings import sign_in_limiter
from app.core.config import settings
from app.core.db import utcnow
from app.domain import outbox, settings_store
from app.domain.models import File, Message, Setting, Thread
from app.mail import microsoft, sender, sync, transport
from tests.conftest import make_user, sign_in
from tests.mail_servers import make_mail

START, FINISH = "/api/v1/settings/mailbox/microsoft/start", "/api/v1/settings/mailbox/microsoft/finish"


class Microsoft:
    def __init__(self):
        self.person, self.shared, self.granted = "ops@acme.example", {}, None
        self.mails: dict[str, dict] = {}  # id -> {raw, folder, isRead, n}
        self.drafts: dict[str, dict] = {}
        self.sent: list[dict] = []
        self.challenge = None
        self.valid, self.refresh, self.count = set(), "r0", 0
        self.fail: dict[str, httpx.Response | Exception] = {}  # part of "METHOD path" -> answer once
        self.expired_links = False
        self.uploads: dict[str, bytes] = {}
        self.asked: list[str] = []

    def add(self, raw=None, *, folder="inbox", read=False, **kw) -> str:
        self.count += 1
        key = f"AAMk/{self.count}="
        self.mails[key] = {"raw": raw or make_mail(**kw), "folder": folder, "isRead": read, "n": self.count}
        return key

    def _tokens(self):
        self.count += 1
        access, self.refresh = f"access-{self.count}", f"refresh-{self.count}"
        self.valid.add(access)
        scope = self.granted or "Mail.ReadWrite Mail.Send User.Read Mail.ReadWrite.Shared Mail.Send.Shared"
        body = {"access_token": access, "refresh_token": self.refresh, "expires_in": 3600, "scope": scope}
        return httpx.Response(200, json=body)

    def _login(self, request):
        form = {k: v[0] for k, v in parse_qs(request.content.decode()).items()}
        if form["client_secret"] != "app-secret":
            return httpx.Response(401, json={"error": "invalid_client"})
        if form["grant_type"] == "refresh_token":
            return self._tokens() if form["refresh_token"] == self.refresh else self._gone()
        proof = base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"].encode()).digest()).decode().rstrip("=")
        return self._tokens() if form["code"] == "good-code" and proof == self.challenge else self._gone()

    @staticmethod
    def _gone():
        return httpx.Response(400, json={"error": "invalid_grant", "error_description": "AADSTS70008"})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url, method = request.url, request.method
        path = unquote(url.path)
        self.asked.append(f"{method} {path}")
        if url.host == "upload.example":
            assert "authorization" not in request.headers
            self.uploads[path] = self.uploads.get(path, b"") + request.content
            return httpx.Response(200 if request.headers["content-range"].endswith("x") else 202, json={})
        if url.host == "login.microsoftonline.com":
            return self._login(request)
        assert url.host == "graph.microsoft.com"
        if request.headers["authorization"].removeprefix("Bearer ") not in self.valid:
            return httpx.Response(401, json={"error": {"code": "InvalidAuthenticationToken"}})
        for key in [k for k in self.fail if k in f"{method} {path}"]:
            answer = self.fail.pop(key)
            if isinstance(answer, Exception):
                raise answer
            return answer
        if path == "/v1.0/me":
            return httpx.Response(200, json={"mail": self.person, "userPrincipalName": self.person})
        path = path.removeprefix("/v1.0")
        if path.startswith("/users/"):
            _, _, who, path = path.split("/", 3)
            path = f"/{path}"
            if who not in self.shared:
                return httpx.Response(404, json={"error": {"code": "ErrorItemNotFound"}})
        else:
            path = path.removeprefix("/me")
        return self._graph(method, path, request)

    def _graph(self, method, path, request):
        if path == "/mailFolders/inbox":
            return httpx.Response(200, json={"id": "inbox"})
        if path.endswith("/messages/delta"):
            return self._delta(path.split("/")[2], dict(request.url.params), str(request.url).split("?")[0])
        if path == "/messages" and method == "GET":
            ref = request.url.params["$filter"].split("'")[1]
            found = [{"id": k} for k, m in self.mails.items() if self._ref(m["raw"]) == ref]
            return httpx.Response(200, json={"value": found})
        if path == "/messages":
            assert request.headers["content-type"] == "text/plain"
            self.count += 1
            raw, key = base64.b64decode(request.content), f"draft/{self.count}"
            assert len(request.content) < 4 * 1024 * 1024
            self.drafts[key] = {"raw": raw, "files": [], "bcc": [], "ref": f"<theirs-{self.count}@outlook.example>"}
            return httpx.Response(201, json={"id": key, "internetMessageId": self.drafts[key]["ref"]})
        key = path.removeprefix("/messages/")
        if key.endswith("/$value"):
            mail = self.mails.get(key.removesuffix("/$value"))
            return httpx.Response(200, content=mail["raw"]) if mail else httpx.Response(404, json={})
        if key.endswith("/attachments/createUploadSession"):
            self.drafts[key.split("/attachments")[0]]["files"].append(json.loads(request.content)["AttachmentItem"])
            return httpx.Response(201, json={"uploadUrl": "https://upload.example/session?key=1"})
        if key.endswith("/attachments"):
            self.drafts[key.removesuffix("/attachments")]["files"].append(json.loads(request.content))
            return httpx.Response(201, json={})
        if key.endswith("/send"):
            self.sent.append(self.drafts.pop(key.removesuffix("/send")))
            return httpx.Response(202)
        if method == "DELETE":
            self.drafts.pop(key)
            return httpx.Response(204)
        body = json.loads(request.content)
        if "bccRecipients" in body:
            self.drafts[key]["bcc"] = [r["emailAddress"]["address"] for r in body["bccRecipients"]]
        else:
            self.mails[key] |= body
        return httpx.Response(200, json={})

    @staticmethod
    def _ref(raw):
        return message_from_bytes(raw, policy=policy.default)["Message-ID"]

    def _delta(self, folder, params, address):
        if self.expired_links and "token" in params:
            self.expired_links = False
            return httpx.Response(410, json={"error": {"code": "syncStateNotFound"}})
        after = int(params.get("token", 0))
        rows = [(k, m) for k, m in self.mails.items() if m["folder"] == folder and m["n"] > after]
        page, rest = rows[:3], rows[3:]
        value = [
            {"id": k, "internetMessageId": self._ref(m["raw"]), "isRead": m["isRead"], "isDraft": False}
            for k, m in page
        ]
        value.append({"id": "old", "@removed": {"reason": "deleted"}})
        last = page[-1][1]["n"] if page else after
        kind = "@odata.nextLink" if rest else "@odata.deltaLink"
        return httpx.Response(200, json={"value": value, kind: f"{address}?token={last}"})


@pytest.fixture
def cloud(monkeypatch):
    fake = Microsoft()
    monkeypatch.setattr(settings, "microsoft_client_id", "app-id")
    monkeypatch.setattr(settings, "microsoft_client_secret", "app-secret")
    monkeypatch.setattr(microsoft, "transport", httpx.MockTransport(fake))
    microsoft._tokens.clear()
    sign_in_limiter.hits.clear()
    return fake


def begin(client, cloud, **body):
    started = client.post(START, json=body)
    assert started.status_code == 200, started.text
    query = {k: v[0] for k, v in parse_qs(urlsplit(started.json()["url"]).query).items()}
    cloud.challenge = query["code_challenge"]
    return query


def connect(client, cloud, **body):
    state = begin(client, cloud, **body)["state"]
    return client.post(FINISH, json={"code": "good-code", "state": state})


@pytest.fixture
def connected(client, cloud, db):
    done = connect(client, cloud)
    assert done.status_code == 200, done.text
    db.expire_all()
    return cloud


def test_signing_in(client, cloud, db):
    query = begin(client, cloud)
    assert query["redirect_uri"].endswith("/connect/microsoft")
    assert "Shared" not in query["scope"]  # private accounts do not know those
    done = client.post(FINISH, json={"code": "good-code", "state": query["state"]}).json()
    assert (done["provider"], done["email_address"], done["connected"]) == ("microsoft", "ops@acme.example", True)
    assert not any("refresh-" in str(row.value) or "access-" in str(row.value) for row in db.query(Setting))
    assert "refresh-" not in client.get("/api/v1/settings/mailbox").text
    # The same answer does not work twice.
    again = client.post(FINISH, json={"code": "good-code", "state": query["state"]})
    assert again.status_code == 400


def test_nobody_else_can_finish_a_sign_in(client, cloud, db):
    """Sending the link to a stranger must not get anyone the stranger's mail."""
    state = begin(client, cloud)["state"]
    other = sign_in(db, make_user(db, "admin", "admin@example.com"))
    assert other.post(FINISH, json={"code": "good-code", "state": state}).status_code == 400
    seller = sign_in(db, make_user(db, "sales", "sales@example.com"))
    assert seller.post(START, json={}).status_code == 403
    assert seller.post(FINISH, json={"code": "good-code", "state": state}).status_code == 403
    assert client.post(FINISH, json={"code": "good-code", "state": "guess"}).status_code == 400
    assert client.post(FINISH, json={"code": "good-code", "state": ""}).status_code == 422


def test_a_sign_in_runs_out(client, cloud, db, owner):
    state = begin(client, cloud)["state"]
    key = microsoft._key(owner.id)
    late = settings_store.get(db, key) | {"until": (utcnow() - timedelta(seconds=1)).isoformat()}
    settings_store.put(db, key, late)
    db.commit()
    assert client.post(FINISH, json={"code": "good-code", "state": state}).status_code == 400


def test_it_has_to_be_set_up_and_fully_allowed(client, cloud, monkeypatch):
    cloud.granted = "Mail.ReadWrite User.Read"
    refused = connect(client, cloud)
    assert refused.status_code == 400 and "read and send" in refused.json()["detail"]
    monkeypatch.setattr(settings, "microsoft_client_secret", "")
    assert client.get("/api/v1/settings/mailbox").json()["microsoft_available"] is False
    assert client.post(START, json={}).status_code == 409


def test_a_shared_address(client, cloud, db, scoped):
    refused = connect(client, cloud, shared_address="desk@acme.example")
    assert refused.status_code == 400 and "Full Access" in refused.json()["detail"]
    cloud.shared = {"desk@acme.example": True}
    done = connect(client, cloud, shared_address="Desk@acme.example").json()
    assert (done["email_address"], done["signed_in_as"]) == ("desk@acme.example", "ops@acme.example")
    cloud.add(ref="<a@acme.com>")
    cloud.asked.clear()
    assert sync.sync_mailbox() == 1
    assert all("/users/desk@acme.example/" in x for x in cloud.asked if "messages" in x)


def test_reading(connected, db, scoped):
    cloud = connected
    old = cloud.add(ref="<read@acme.com>", read=True)
    new = [cloud.add(ref=f"<n{i}@acme.com>", subject=f"Rates {i}") for i in range(7)]  # more than a page
    assert sync.sync_mailbox() == 7
    assert all(cloud.mails[k]["isRead"] for k in new)
    assert sync.sync_mailbox() == 0
    # Read on a phone before we came by. It still counts, now that we are past the first look.
    cloud.add(ref="<phone@acme.com>", read=True)
    assert sync.sync_mailbox() == 1
    refs = {m.message_ref for m in db.query(Message)}
    assert "<phone@acme.com>" in refs and cloud._ref(cloud.mails[old]["raw"]) not in refs


def test_a_limit_leaves_the_rest_for_next_time(connected, db, scoped, monkeypatch):
    monkeypatch.setattr(settings, "max_emails_per_check", 4)
    for i in range(10):
        connected.add(ref=f"<n{i}@acme.com>")
    assert [sync.sync_mailbox() for _ in range(4)] == [4, 4, 2, 0]


def test_an_old_bookmark_starts_again_without_doubles(connected, db, scoped):
    connected.add(ref="<one@acme.com>")
    assert sync.sync_mailbox() == 1
    connected.add(ref="<two@acme.com>", read=True)
    connected.expired_links = True
    assert sync.sync_mailbox() == 1
    assert db.query(Message).count() == 2


def test_one_that_cannot_be_stored_is_tried_again_and_then_left(connected, db, scoped, monkeypatch):
    real, broken = sync.ingest, {"on": True}

    def ingest(db, mail, source="mailbox"):
        if "Broken" in mail.subject and broken["on"]:
            raise RuntimeError("no")
        return real(db, mail, source)

    monkeypatch.setattr(sync, "ingest", ingest)
    connected.add(ref="<bad@acme.com>", subject="Broken")
    connected.add(ref="<good@acme.com>")
    assert sync.sync_mailbox() == 1
    broken["on"] = False
    assert sync.sync_mailbox() == 1
    broken["on"] = True
    connected.add(ref="<worse@acme.com>", subject="Broken again")
    for _ in range(sync.MAX_TRIES + 2):
        assert sync.sync_mailbox() == 0
    connected.asked.clear()
    sync.sync_mailbox()
    assert not any("$value" in x for x in connected.asked)


def test_a_token_that_ran_out_is_renewed_and_kept(connected, db, scoped):
    before = settings_store.mailbox(db).token
    connected.valid.clear()
    connected.add(ref="<one@acme.com>")
    assert sync.sync_mailbox() == 1
    db.expire_all()
    after = settings_store.mailbox(db)
    assert after.token == connected.refresh != before
    # Signed out at Microsoft: a person has to know, and what to do.
    connected.valid.clear()
    connected.refresh = "something else"
    with pytest.raises(transport.MailboxError, match="Sign in again"):
        sync.sync_mailbox()


def test_the_bookmark_cannot_lead_the_token_elsewhere(connected, db, scoped):
    sync.sync_mailbox()
    saved = settings_store.get(db, "mailbox_cursor_inbox")
    settings_store.put(db, "mailbox_cursor_inbox", saved | {"link": "https://graph.microsoft.com.evil.example/x"})
    db.commit()
    with pytest.raises(transport.MailboxError):
        sync.sync_mailbox()


def reply(db, owner, **kw):
    values = {"author": "user", "kind": "reply", "title": "Reply", "to": ["omar@acme.com"], "subject": "Hello"}
    item = outbox.queue(db, body="Hi Omar", user=owner, **values | kw)
    item.send_at = utcnow()
    db.commit()
    return item


def test_sending(connected, db, owner):
    item = reply(db, owner, cc=["sara@acme.com"], bcc=["boss@example.com"])
    assert sender.deliver_due(db) == 1
    (left,) = connected.sent
    mail = message_from_bytes(left["raw"], policy=policy.default)
    assert mail["To"] == "omar@acme.com" and mail["Cc"] == "sara@acme.com" and mail["Bcc"] is None
    assert left["bcc"] == ["boss@example.com"]
    db.refresh(item)
    assert item.status == "sent"
    # Their answer will name the id Microsoft gave it.
    assert db.query(Message).one().message_ref == left["ref"]
    thread = db.query(Thread).one()
    connected.add(ref="<answer@acme.com>", reply_to=left["ref"], subject="Re: Hello")
    from app.core import tenancy

    with tenancy.scope(1):
        assert sync.sync_mailbox() == 1
    db.expire_all()
    assert {m.thread_id for m in db.query(Message)} == {thread.id}


def test_big_files_go_up_apart(connected, db, owner):
    data = {"small.pdf": b"a" * 1000, "scan.pdf": bytes(range(256)) * 30_000}
    rows = [File(filename=n, content_type="application/pdf", size=len(d), data=d) for n, d in data.items()]
    db.add_all(rows)
    db.commit()
    reply(db, owner, file_ids=[f.id for f in rows])
    assert sender.deliver_due(db) == 1
    (left,) = connected.sent
    assert [f["name"] for f in left["files"]] == ["small.pdf", "scan.pdf"]
    assert connected.uploads["/session"] == data["scan.pdf"]


@pytest.mark.parametrize(
    "where, answer, says, drafts",
    [
        ("POST /v1.0/me/messages", httpx.Response(503, json={}), "busy", 0),
        ("/send", httpx.Response(403, json={"error": {"code": "ErrorSendAsDenied"}}), "does not allow", 0),
        ("/send", httpx.ReadTimeout("slow"), "may have been sent", 1),
        ("/send", httpx.Response(504, json={}), "may have been sent", 1),
    ],
)
def test_when_sending_fails(connected, db, owner, where, answer, says, drafts):
    item = reply(db, owner)
    connected.fail[where] = answer
    sender.deliver_due(db)
    db.refresh(item)
    assert item.status == "failed" and says in item.error
    assert not connected.sent and len(connected.drafts) == drafts
    assert sender.deliver_due(db) == 0  # never twice by itself


def test_a_file_that_was_never_stored_is_fetched(connected, db, scoped, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    connected.add(ref="<big@acme.com>", files=[("bl.pdf", "application/pdf", b"%PDF-1.4 hello")])
    assert sync.sync_mailbox() == 1
    file = db.query(File).one()
    assert any("GET /v1.0/me/messages" == x for x in connected.asked)  # reading it already needed it again
    connected.mails["filed elsewhere"] = connected.mails.popitem()[1]
    assert transport.fetch_attachment(db, file).startswith(b"%PDF-1.4 hello")


def test_going_back_to_a_password(connected, client, db):
    ok = client.post("/api/v1/settings/mailbox/test", json=_box(password="x")).status_code
    assert ok == 200
    assert client.put("/api/v1/settings/mailbox", json=_box(password=None)).status_code == 400
    saved = client.put("/api/v1/settings/mailbox", json=_box(password="new one")).json()
    assert saved["provider"] == "password" and saved["connected"]
    db.expire_all()
    box = settings_store.mailbox(db)
    assert (box.token, box.password) == ("", "new one")


def _box(**kw):
    return {
        "email_address": "ops@acme.example", "imap_server": "127.0.0.1", "imap_port": 9,
        "smtp_server": "127.0.0.1", "smtp_port": 9, **kw,
    }  # fmt: skip
