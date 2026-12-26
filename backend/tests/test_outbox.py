from datetime import timedelta

import pytest

from app.core.db import utcnow
from app.domain import models as m
from app.domain import outbox

API = "/api/v1/outbox"


@pytest.fixture
def thread(db):
    now = utcnow()
    row = m.Thread(subject="Tiles", contact_email="omar@acme.com", needs_reply=True, last_inbound_at=now)
    row.messages.append(m.Message(direction="in", from_email="omar@acme.com", message_ref="<a@acme.com>"))
    db.add(row)
    db.commit()
    return row


def draft(db, thread=None, author="status_responder", kind="status_update", to="omar@acme.com", **kw):
    item = outbox.queue(
        db,
        author=author,
        kind=kind,
        title="Update",
        to=[to],
        subject="Re: Tiles",
        body="It sailed.",
        thread=thread,
        **kw,
    )
    db.commit()
    return item


def test_lists_by_status(client, db, thread):
    first, second = draft(db, thread), draft(db, to="new@person.com", author="intake")
    out = client.get(API).json()
    assert [i["id"] for i in out["items"]] == [first.id, second.id] and out["total"] == 2
    assert [i["first_time_recipient"] for i in out["items"]] == [False, True]
    assert [i["id"] for i in client.get(f"{API}?author=intake").json()["items"]] == [second.id]
    assert client.get(f"{API}?status=sent").json()["total"] == 0


def test_list_does_not_query_per_item(client, db, thread):
    from sqlalchemy import event

    from app.core.db import engine

    def count(n):
        for i in range(n):
            quote = m.Quote(ref=f"Q-{n}{i}", kind="freight")
            file = m.File(filename="a.pdf", data=b"x", size=1)
            db.add_all([quote, file])
            db.flush()
            draft(db, thread, to=f"p{n}{i}@x.com", quote=quote, file_ids=[file.id])
        seen = []
        event.listen(engine, "before_cursor_execute", hook := lambda *a: seen.append(a[2]))
        client.get(f"{API}?limit=200")
        event.remove(engine, "before_cursor_execute", hook)
        return len(seen)

    client.get(API)
    assert count(2) == count(12)


def test_edit_remembers_the_first_wording(client, db, thread):
    item = draft(db, thread)
    out = client.patch(f"{API}/{item.id}", json={"body": "It sailed yesterday."}).json()
    assert out["edited"] and out["body"] == "It sailed yesterday."
    client.patch(f"{API}/{item.id}", json={"body": "Third version"})
    db.expire_all()
    assert db.get(m.OutboxItem, item.id).original_body == "It sailed."
    assert client.patch(f"{API}/{item.id}", json={"body": "It sailed."}).json()["edited"] is False
    assert client.patch(f"{API}/{item.id}", json={"to": ["Other@Acme.com"]}).json()["to_emails"] == ["Other@Acme.com"]
    assert client.patch(f"{API}/{item.id}", json={"to": ["not an address"]}).status_code == 422


def test_approve_undo_dismiss(client, db, thread):
    item = draft(db, thread)
    out = client.post(f"{API}/{item.id}/approve").json()
    assert out["status"] == "scheduled" and out["send_at"]
    db.expire_all()
    assert (thread.state, thread.needs_reply) == ("waiting", False)
    assert client.post(f"{API}/{item.id}/approve").status_code == 409
    assert client.patch(f"{API}/{item.id}", json={"body": "x"}).status_code == 409
    assert client.post(f"{API}/{item.id}/undo").json()["status"] == "pending"
    db.expire_all()
    assert (thread.state, thread.needs_reply) == ("open", True)
    assert client.post(f"{API}/{item.id}/undo").status_code == 409
    assert client.post(f"{API}/{item.id}/dismiss").json()["status"] == "dismissed"
    assert client.post(f"{API}/{item.id}/dismiss").status_code == 409


def test_what_has_left_cannot_be_stopped(client, db, thread):
    item = draft(db, thread)
    item.status = "sent"
    db.commit()
    for action in ("approve", "undo", "dismiss"):
        r = client.post(f"{API}/{item.id}/{action}")
        assert r.status_code == 409 and "already been sent" in r.json()["detail"]
    assert client.get(f"{API}/999").status_code == 404


def test_bulk(client, db, thread):
    a, b, c = draft(db, thread), draft(db, thread), draft(db, thread)
    b.status = "sent"
    db.commit()
    out = client.post(f"{API}/approve", json={"ids": [a.id, b.id, 999]}).json()
    assert out["done"] == [a.id] and set(out["skipped"]) == {str(b.id), "999"}
    assert client.post(f"{API}/dismiss", json={"ids": [a.id, c.id]}).json()["done"] == [a.id, c.id]


def test_a_dedupe_key_works_once_even_after_no(client, db, thread):
    item = draft(db, thread, dedupe_key="x")
    client.post(f"{API}/{item.id}/dismiss")
    assert draft(db, thread, dedupe_key="x") is None


def test_a_failed_mail_can_be_tried_again(client, db, thread):
    item = draft(db, thread)
    item.status, item.error = "failed", "No such user"
    db.commit()
    client.patch(f"{API}/{item.id}", json={"to": ["omar@acme.co"]})
    out = client.post(f"{API}/{item.id}/approve").json()
    assert (out["status"], out["error"]) == ("scheduled", None)
    db.refresh(item)
    assert item.send_at > utcnow() - timedelta(seconds=1)
