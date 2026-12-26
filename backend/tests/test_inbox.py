from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.core.db import utcnow
from app.domain import models as m
from app.main import app
from tests.conftest import make_user

API = "/api/v1"


def make_thread(db, subject="Rates to Jeddah", *, inbound=True, sender="omar@acme.com", text="Hello", **values):
    now = utcnow()
    values = {"needs_reply": inbound, "reply_due_at": now if inbound else None, "last_inbound_at": now, **values}
    thread = m.Thread(subject=subject, contact_name="Omar", contact_email=sender, message_count=1, **values)
    thread.messages.append(
        m.Message(direction="in", from_email=sender, subject=subject, body_text=text, message_ref=f"<{uuid4()}@x.com>")
    )
    db.add(thread)
    db.commit()
    return thread


@pytest.fixture
def viewer(db):
    c = TestClient(app)
    c.headers["Authorization"] = f"Bearer {security.issue_token(db, make_user(db, 'viewer', 'v@example.com'), 1)}"
    return c


def ids(response):
    assert response.status_code == 200, response.text
    return [t["id"] for t in response.json()["items"]]


def test_views_and_counts_agree(client, db, owner):
    late = make_thread(db, "late", reply_due_at=utcnow() - timedelta(hours=5))
    soon = make_thread(db, "soon", reply_due_at=utcnow() + timedelta(hours=1), assignee_id=owner.id)
    never = make_thread(db, "no deadline", reply_due_at=None)
    waiting = make_thread(db, "waiting", inbound=False, state="waiting", category="rate_reply")
    make_thread(db, "spam", state="spam", category="spam", inbound=False)
    make_thread(db, "zzz", state="snoozed", inbound=False, snoozed_until=utcnow() + timedelta(days=1))

    assert ids(client.get(f"{API}/threads?view=needs_reply")) == [late.id, soon.id, never.id]
    assert ids(client.get(f"{API}/threads?view=waiting")) == [waiting.id]
    assert ids(client.get(f"{API}/threads?view=mine")) == [soon.id]
    assert len(ids(client.get(f"{API}/threads?view=all"))) == 5
    counts = client.get(f"{API}/threads/counts").json()
    assert counts == {
        "needs_reply": 3, "open": 3, "waiting": 1, "snoozed": 1, "unassigned": 2, "mine": 1,
        "by_category": {"other": 3, "rate_reply": 1},
    }  # fmt: skip
    for view in ("needs_reply", "open", "waiting", "snoozed", "unassigned", "mine"):
        assert client.get(f"{API}/threads?view={view}").json()["total"] == counts[view], view


def test_search_treats_wildcards_as_text(client, db):
    percent = make_thread(db, "Discount 50% off")
    make_thread(db, "Discount 500 off")
    under = make_thread(db, "x", text="file po_77.pdf")
    make_thread(db, "y", text="file poX77.pdf")
    shipment = m.Shipment(ref="S-1009", container_no="MSKU1234565")
    linked = make_thread(db, "linked", shipment=shipment)
    assert ids(client.get(f"{API}/threads", params={"q": "50%"})) == [percent.id]
    assert ids(client.get(f"{API}/threads", params={"q": "po_77"})) == [under.id]
    assert ids(client.get(f"{API}/threads", params={"q": "msku1234565"})) == [linked.id]
    assert ids(client.get(f"{API}/threads", params={"q": "\\"})) == []


def test_list_does_not_query_per_row(client, db):
    from sqlalchemy import event

    from app.core.db import engine

    def count(n):
        for i in range(n):
            quote = m.Quote(ref=f"Q-{n}{i}", kind="freight")
            make_thread(db, f"t{i}", quote=quote, customer=m.Customer(name=f"c{i}"))
        seen = []
        event.listen(engine, "before_cursor_execute", hook := lambda *a: seen.append(a[2]))
        client.get(f"{API}/threads?limit=200")
        event.remove(engine, "before_cursor_execute", hook)
        return len(seen)

    client.get(f"{API}/threads")  # the first request also notes when we were last seen
    assert count(2) == count(12)


def test_patch_only_changes_what_was_sent(client, db, owner):
    thread = make_thread(db, assignee_id=owner.id)
    out = client.patch(f"{API}/threads/{thread.id}", json={"unread": False}).json()
    assert out["unread"] is False and out["assignee"]["id"] == owner.id
    assert not out["events"]
    out = client.patch(f"{API}/threads/{thread.id}", json={"assignee_id": None, "priority": "urgent"}).json()
    assert out["assignee"] is None
    assert {e["text"] for e in out["events"]} == {"Unassigned", "Set the priority to urgent"}


@pytest.mark.parametrize(
    "patch, status",
    [
        ({"label_id": 999}, 400),
        ({"quote_id": 999}, 400),
        ({"state": None}, 400),
        ({"state": "snoozed"}, 400),
        ({"snoozed_until": "2020-01-01T00:00:00Z"}, 400),
        ({"snoozed_until": "2999-01-01T00:00:00Z", "state": "done"}, 400),
        ({"nonsense": 1}, 422),
    ],
)
def test_patch_refuses_nonsense(client, db, patch, status):
    thread = make_thread(db)
    assert client.patch(f"{API}/threads/{thread.id}", json=patch).status_code == status


def test_missing_thread_is_404(client):
    for method, path in (("get", ""), ("patch", ""), ("post", "/reply"), ("post", "/notes")):
        body = {"body": "x"} if path == "/reply" else {"text": "x"} if path == "/notes" else {}
        kw = {} if method == "get" else {"json": body}
        assert getattr(client, method)(f"{API}/threads/999{path}", **kw).status_code == 404


def test_snooze_and_spam(client, db):
    thread = make_thread(db)
    out = client.patch(f"{API}/threads/{thread.id}", json={"snoozed_until": "2999-01-01T10:00:00+03:00"}).json()
    assert (out["state"], out["snoozed_until"]) == ("snoozed", "2999-01-01T07:00:00Z")
    assert client.patch(f"{API}/threads/{thread.id}", json={"snoozed_until": None}).json()["state"] == "open"
    out = client.patch(f"{API}/threads/{thread.id}", json={"state": "spam"}).json()
    assert (out["category"], out["needs_reply"]) == ("spam", False)
    out = client.patch(f"{API}/threads/{thread.id}", json={"state": "open"}).json()
    assert (out["category"], out["state"], out["needs_reply"]) == ("other", "open", True)


def test_bulk(client, db):
    a, b = make_thread(db, "a"), make_thread(db, "b")
    out = client.post(f"{API}/threads/bulk", json={"ids": [a.id, 999, b.id], "patch": {"state": "done"}}).json()
    assert out == {"done": [a.id, b.id], "skipped": {"999": "No such conversation"}}
    assert client.get(f"{API}/threads?view=done").json()["total"] == 2


def test_reply_moves_to_waiting_and_undo_gives_it_back(client, db):
    thread = make_thread(db, "Rates\r\n to Jeddah")
    agent = m.OutboxItem(
        author="intake",
        kind="missing_info",
        title="t",
        to_emails=["omar@acme.com"],
        subject="s",
        body="b",
        thread=thread,
    )
    db.add(agent)
    db.commit()
    item = client.post(f"{API}/threads/{thread.id}/reply", json={"body": "On it"}).json()
    assert item["to_emails"] == ["omar@acme.com"]
    assert item["subject"] == "Re: Rates to Jeddah"
    assert (item["status"], item["first_time_recipient"]) == ("scheduled", False)
    out = client.get(f"{API}/threads/{thread.id}").json()
    assert (out["state"], out["needs_reply"], out["reply_due_at"]) == ("waiting", False, None)
    assert [i["id"] for i in out["outbox"]] == [item["id"]]  # the agent's draft was overtaken

    # A double click does not send twice.
    assert client.post(f"{API}/threads/{thread.id}/reply", json={"body": "On it"}).json()["id"] == item["id"]

    assert client.post(f"{API}/outbox/{item['id']}/undo").json()["status"] == "pending"
    out = client.get(f"{API}/threads/{thread.id}").json()
    assert (out["state"], out["needs_reply"]) == ("open", True) and out["reply_due_at"]


def test_reply_never_goes_to_ourselves(client, db, monkeypatch):
    from app.domain import settings_store

    settings_store.put(db, "mailbox", {"email_address": "omar@acme.com"})
    db.commit()
    thread = make_thread(db)
    assert client.post(f"{API}/threads/{thread.id}/reply", json={"body": "x"}).status_code == 400
    assert (
        client.post(
            f"{API}/threads/{thread.id}/reply", json={"body": "x", "file_ids": [5], "to": ["a@b.co"]}
        ).status_code
        == 400
    )


def test_compose_and_notes(client, db):
    body = {"to": ["new@person.com"], "subject": "Hello\nBcc: evil@x.com", "body": "Hi"}
    item = client.post(f"{API}/mail/compose", json=body).json()
    assert item["subject"] == "Hello Bcc: evil@x.com" and item["first_time_recipient"] is True
    thread = make_thread(db)
    assert client.post(f"{API}/threads/{thread.id}/notes", json={"text": "call him"}).json()["verb"] == "note"


def test_sync_needs_a_mailbox(client, db):
    from app.domain import settings_store

    assert client.post(f"{API}/mail/sync").status_code == 400
    settings_store.save_mailbox(db, email_address="us@ours.com", password="x")
    db.commit()
    assert client.post(f"{API}/mail/sync").status_code == 200
    db.expire_all()
    assert settings_store.get(db, "sync_requested")


def test_start_quote_once(client, db):
    thread = make_thread(db, text="Please quote 2x40HC of ceramic tiles from Shanghai to Jeddah, 24 tons")
    out = client.post(f"{API}/threads/{thread.id}/quote").json()
    assert (out["origin"], out["destination"], out["equipment"], out["weight_kg"]) == (
        "Shanghai",
        "Jeddah",
        "2 x 40HC",
        24000,
    )
    assert out["contact_email"] == "omar@acme.com" and out["thread_id"] == thread.id
    assert client.post(f"{API}/threads/{thread.id}/quote").json()["id"] == out["id"]


def test_viewer_can_look_but_not_touch(viewer, db):
    thread = make_thread(db)
    assert viewer.get(f"{API}/threads").status_code == 200
    assert viewer.get(f"{API}/threads/{thread.id}").status_code == 200
    for method, path, body in (
        ("patch", f"/threads/{thread.id}", {"unread": False}),
        ("post", "/threads/bulk", {"ids": [thread.id], "patch": {"state": "done"}}),
        ("post", f"/threads/{thread.id}/reply", {"body": "x"}),
        ("post", f"/threads/{thread.id}/draft", {}),
        ("post", f"/threads/{thread.id}/notes", {"text": "x"}),
        ("post", f"/threads/{thread.id}/reprocess", None),
        ("post", f"/threads/{thread.id}/quote", None),
        ("post", "/mail/compose", {"to": ["a@b.co"], "subject": "x", "body": "x"}),
        ("post", "/mail/sync", None),
        ("patch", "/agents/intake", {"mode": "off"}),
        ("post", "/outbox/approve", {"ids": [1]}),
    ):
        assert getattr(viewer, method)(f"{API}{path}", json=body).status_code == 403, path


def test_draft_and_reprocess(client, db):
    thread = make_thread(db, text="Please quote 2x40HC of ceramic tiles from Shanghai to Jeddah, 24 tons")
    out = client.post(f"{API}/threads/{thread.id}/draft", json={"instruction": "We will call you."}).json()
    assert out["ai"] is False and "We will call you." in out["body"]
    out = client.post(f"{API}/threads/{thread.id}/reprocess").json()
    assert out["category"] == "quote_request" and out["quote"]["ref"].startswith("Q-")
    empty = m.Thread(subject="only ours", contact_email="a@b.co")
    db.add(empty)
    db.commit()
    assert client.post(f"{API}/threads/{empty.id}/reprocess").status_code == 400
