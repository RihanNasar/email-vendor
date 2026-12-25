"""Sync, intake and sending, against real local IMAP and SMTP servers where the wire matters."""

import logging
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.automation import config as agent_config
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import models as m
from app.domain import outbox, settings_store
from app.mail import fraud, intake, parser, sender, sync, transport
from app.services import quotes, threads
from tests.mail_servers import PASSWORD, imap_server, make_mail, smtp_server

US = "us@fortunepro.com"
REQUEST = (
    "Hi,\n\nPlease quote 2x40HC of ceramic tiles from Shanghai to Jeddah.\nTotal weight 24 tons. "
    "Cargo ready 5 May 2030.\n\nRegards,\nOmar"
)


@pytest.fixture(autouse=True)
def own_mailbox(db):
    settings_store.save_mailbox(
        db, email_address=US, password=PASSWORD, smtp_server="localhost", imap_server="localhost"
    )
    db.commit()


def take_in(db, raw=None, *, process=True, **kw):
    """One mail, the way sync does it."""
    thread = sync.ingest(db, parser.parse(raw or make_mail(**kw)))
    db.commit()
    if thread and process:
        last = db.scalar(
            select(m.Message).where(m.Message.thread_id == thread.id).order_by(m.Message.id.desc()).limit(1)
        )
        intake.process(db, thread, last)
    return thread


def vendor(db, company="Gulf Line", email="rates@gulfline.com", **kw):
    row = m.Partner(company=company, email=email, contact_name="Sam", kind="carrier", **kw)
    db.add(row)
    db.commit()
    return row


def asked(db, quote, partner, ref="<ask-1@fortunepro.com>", status="sent"):
    row = m.RateRequest(
        quote=quote, partner=partner, status=status, message_ref=ref, sent_at=utcnow() - timedelta(hours=1)
    )
    quote.stage = "sourcing"
    db.add(row)
    db.commit()
    return row


def sourcing_quote(db):
    thread = take_in(db, text=REQUEST, ref="<c1@acme.com>")
    return thread, thread.quote


def queued(db, **kw):
    values = {
        "author": "user",
        "kind": "reply",
        "title": "t",
        "to": ["omar@acme.com"],
        "subject": "Hi",
        "body": "Hello",
    }
    item = outbox.queue(db, **{**values, **kw})
    item.status, item.send_at = "scheduled", utcnow() - timedelta(seconds=1)
    db.commit()
    return item


def drafts(db, **kw):
    return list(db.scalars(select(m.OutboxItem).filter_by(**kw).order_by(m.OutboxItem.id)))


def event_verbs(db, thread):
    return [e.verb for e in db.scalars(select(m.Event).filter_by(entity_type="thread", entity_id=thread.id))]


# --- Storing and threading ----------------------------------------------------------------


def test_same_mail_twice_is_stored_once(db):
    raw = make_mail(ref="<a@acme.com>")
    assert take_in(db, raw, process=False)
    assert take_in(db, raw, process=False) is None
    without_id = make_mail(text="no id", sent_at=utcnow())
    assert take_in(db, without_id, process=False)
    assert take_in(db, without_id, process=False) is None
    assert db.query(m.Message).count() == 2


def test_new_mail_wants_an_answer_in_time(db):
    thread = take_in(db, process=False)
    assert (thread.state, thread.unread, thread.needs_reply, thread.message_count) == ("open", True, True, 1)
    assert (thread.contact_email, thread.contact_name) == ("omar@acme.com", "Omar Hassan")
    due = thread.reply_due_at
    assert abs((due - utcnow()) - timedelta(hours=settings_store.company(db).reply_target_hours)) < timedelta(minutes=1)
    # Asking again does not move the deadline.
    take_in(db, ref="<b@acme.com>", reply_to=thread.root_ref, text="Any news?", process=False)
    assert thread.reply_due_at == due and thread.message_count == 2


@pytest.mark.parametrize("state", ["done", "waiting", "snoozed"])
def test_an_answer_reopens(db, state):
    thread = take_in(db, ref="<a@acme.com>", process=False)
    thread.state, thread.needs_reply, thread.unread = state, False, False
    thread.snoozed_until = utcnow() + timedelta(days=3) if state == "snoozed" else None
    db.commit()
    again = take_in(db, ref="<b@acme.com>", reply_to="<a@acme.com>", process=False)
    assert again.id == thread.id
    assert (thread.state, thread.needs_reply, thread.unread, thread.snoozed_until) == ("open", True, True, None)


def test_our_own_mail_is_outgoing(db):
    thread = take_in(db, ref="<a@acme.com>", process=False)
    take_in(db, sender=US, to="omar@acme.com", ref="<b@us>", reply_to="<a@acme.com>", text="On it", process=False)
    assert [x.direction for x in db.scalars(select(m.Message).order_by(m.Message.id))] == ["in", "out"]
    assert (thread.state, thread.needs_reply, thread.reply_due_at) == ("waiting", False, None)
    assert thread.contact_email == "omar@acme.com"


def test_contact_form_on_our_own_site(db):
    thread = take_in(db, sender=f"Website <{US}>", headers={"Reply-To": "visitor@shop.com"}, process=False)
    assert (thread.messages[0].direction, thread.contact_email) == ("in", "visitor@shop.com")


def test_older_mail_that_arrives_late(db):
    now = utcnow()
    thread = take_in(db, ref="<b@acme.com>", reply_to="<a@acme.com>", text="second", sent_at=now, process=False)
    same = take_in(db, ref="<a@acme.com>", text="first", sent_at=now - timedelta(hours=2), process=False)
    assert same.id == thread.id and thread.preview == "second" and thread.message_count == 2


def test_a_forward_does_not_join_the_old_conversation(db):
    first = take_in(db, ref="<a@acme.com>", process=False)
    body = "See below\n\n---------- Forwarded message ----------\nMessage-ID: <a@acme.com>\nFrom: Omar"
    other = take_in(db, sender="x@other.com", subject="Fwd: Rates", text=body, process=False)
    assert other.id != first.id


def test_a_reference_in_the_subject_only_works_for_the_customer(db):
    thread, quote = sourcing_quote(db)
    subject = f"Re: [{quote.ref}] details"
    assert take_in(db, sender="colleague@acme.com", subject=subject, process=False).id == thread.id
    assert take_in(db, sender="stranger@evil.com", subject=subject, process=False).id != thread.id


def test_big_files_stay_in_the_mailbox(db, monkeypatch):
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    thread = take_in(db, files=[("scan.pdf", "application/pdf", b"%PDF-" + b"x" * 5000)], process=False)
    file = db.query(m.File).one()
    assert file.data is None and file.size == 5005 and thread.has_files


# --- What agents do with it ---------------------------------------------------------------------


def test_a_request_becomes_a_quote(db):
    thread = take_in(db, text=REQUEST)
    quote = thread.quote
    assert thread.category == "quote_request" and "Shanghai" in thread.summary
    assert (quote.origin, quote.destination, quote.equipment, quote.weight_kg) == (
        "Shanghai",
        "Jeddah",
        "2 x 40HC",
        24000,
    )
    assert quote.ready_on == date(2030, 5, 5) and quote.contact_email == "omar@acme.com"
    assert quote.field_meta["weight_kg"]["evidence"] in REQUEST and not quote.field_meta["weight_kg"]["verified"]
    assert thread.customer_id and thread.customer_id == quote.customer_id
    assert "triaged" in event_verbs(db, thread)
    last = thread.messages[-1]
    intake.process(db, thread, last, again=True)
    assert db.query(m.Quote).count() == 1


def test_missing_details_are_asked_for_once_and_withdrawn(db):
    thread = take_in(
        db, ref="<a@acme.com>", subject="Shipping", text="Please quote sea freight from Shanghai to Jeddah."
    )
    (draft,) = drafts(db, author="intake")
    assert draft.status == "pending" and draft.to_emails == ["omar@acme.com"] and draft.subject == "Re: Shipping"
    assert "weight" in draft.body.lower()
    text = "It is 2x40HC of ceramic tiles, 24 tons, ready 5 May 2030."
    take_in(db, ref="<b@acme.com>", reply_to="<a@acme.com>", text=text)
    db.expire_all()
    assert (thread.quote.weight_kg, thread.quote.commodity) == (24000, "Ceramic tiles")
    assert drafts(db, author="intake", status="pending") == []


def test_a_vendor_price_becomes_an_offer_to_check(db):
    customer_thread, quote = sourcing_quote(db)
    gulf = vendor(db)
    asked(db, quote, gulf)
    thread = take_in(
        db,
        sender="Sam <sam@gulfline.com>",
        subject=f"RE: [{quote.ref}] Rate request",
        reply_to="<ask-1@fortunepro.com>",
        text="Hi, our rate is USD 1,850 per 40HC. Transit 24 days, 14 free days.",
    )
    assert thread.id != customer_thread.id
    assert (thread.partner_id, thread.quote_id, thread.category) == (gulf.id, quote.id, "rate_reply")
    (offer,) = quote.offers
    assert offer.needs_review and offer.source == "email" and offer.currency == "USD"
    assert (offer.lines[0]["amount"], offer.transit_days, offer.free_days) == (1850.0, 24, 14)
    assert offer.evidence and db.query(m.RateRequest).one().status == "answered"
    assert db.query(m.Quote).count() == 1  # vendor mail never starts a quote
    intake.process(db, thread, thread.messages[-1], again=True)
    db.expire_all()
    assert len(quote.offers) == 1


def test_a_vendor_who_declines(db):
    _, quote = sourcing_quote(db)
    asked(db, quote, vendor(db))
    take_in(
        db, sender="rates@gulfline.com", reply_to="<ask-1@fortunepro.com>", text="Sorry, we cannot quote this lane."
    )
    assert db.query(m.RateRequest).one().status == "declined" and not quote.offers


def test_a_vendor_question_stays_open_for_a_person(db):
    _, quote = sourcing_quote(db)
    asked(db, quote, vendor(db))
    thread = take_in(db, sender="rates@gulfline.com", reply_to="<ask-1@fortunepro.com>", text="Is the cargo stackable?")
    assert (thread.state, thread.needs_reply) == ("open", True) and not quote.offers
    assert db.query(m.RateRequest).one().status == "sent"


def test_a_late_price_on_a_closed_quote_does_not_stop_anything(db):
    _, quote = sourcing_quote(db)
    asked(db, quote, vendor(db))
    quote.stage = "lost"
    db.commit()
    thread = take_in(db, sender="rates@gulfline.com", reply_to="<ask-1@fortunepro.com>", text="Our rate is USD 1,850.")
    assert not quote.offers and "unclear" in event_verbs(db, thread)
    assert thread.category == "rate_reply"


def test_a_vendor_with_two_open_requests_is_not_guessed(db):
    gulf = vendor(db)
    for i in range(2):
        q = quotes.create_quote(db, fields={"origin": "Shanghai", "destination": "Jeddah"}, actor=intake.TRIAGE)
        asked(db, q, gulf, ref=f"<ask-{i}@x>")
    take_in(db, sender="rates@gulfline.com", subject="Our price", text="Our rate is USD 1,850 all in.")
    assert db.query(m.Offer).count() == 0


INVOICE = (
    "TAX INVOICE\nInvoice No: GL-778\nInvoice date: 3 March 2026\nOcean freight  USD 1,850.00\nTotal due: USD 1,850.00"
)


def test_a_vendor_invoice_is_filed_once(db):
    vendor(db)
    file = [("GL-778 invoice.txt", "text/plain", INVOICE.encode())]
    kw = {
        "sender": "rates@gulfline.com",
        "subject": "Invoice GL-778",
        "text": "Attached is our invoice.",
        "files": file,
    }
    take_in(db, ref="<i1@gulf>", **kw)
    invoice = db.query(m.Invoice).one()
    assert (invoice.number, invoice.total, invoice.currency, invoice.source) == ("GL-778", 1850.0, "USD", "email")
    take_in(db, ref="<i2@gulf>", **kw)  # a payment reminder with the same invoice
    assert db.query(m.Invoice).count() == 1


def test_documents_only_from_people_on_the_job(db):
    customer = m.Customer(name="Acme", email="omar@acme.com")
    shipment = m.Shipment(ref="S-1009", mode="sea", origin="Shanghai", destination="Jeddah", customer=customer)
    shipment.container_no, shipment.contact_email = "MSKU1234565", "omar@acme.com"
    db.add(shipment)
    db.commit()
    packing = [("packing list.txt", "text/plain", b"PACKING LIST\nContainer MSKU1234565\nGross weight 24,000 kg")]
    kw = {"subject": "Documents", "text": "Packing list for MSKU1234565 attached.", "files": packing}
    take_in(db, sender="stranger@evil.com", **kw)
    assert not shipment.documents
    thread = take_in(db, **kw)
    db.refresh(shipment)
    assert [(d.doc_type, d.status) for d in shipment.documents] == [("packing_list", "received")]
    assert thread.shipment_id == shipment.id


def test_status_questions_get_a_draft_only_for_the_customer(db):
    shipment = m.Shipment(
        ref="S-1009", mode="sea", origin="Shanghai", destination="Jeddah", contact_email="omar@acme.com"
    )
    db.add(shipment)
    db.commit()
    kw = {"subject": "Where is my shipment?", "text": "Can you tell me where S-1009 is?"}
    take_in(db, sender="stranger@evil.com", **kw)
    assert drafts(db) == []
    take_in(db, **kw)
    (draft,) = drafts(db)
    assert (draft.author, draft.kind, draft.shipment_id) == ("status_responder", "status_update", shipment.id)


@pytest.mark.parametrize(
    "kw",
    [
        {"headers": {"Auto-Submitted": "auto-replied"}},
        {"headers": {"Precedence": "bulk", "List-Unsubscribe": "<mailto:x@y.z>"}},
        {"sender": "no-reply@acme.com"},
        {"subject": "Automatic reply: Rates"},
    ],
)
def test_machines_never_get_an_answer(db, kw):
    for key in ("intake", "status_responder"):
        agent_config.save(db, key, mode_="auto")
    thread = take_in(db, **{"text": "Please quote sea freight from Shanghai to Jeddah.", **kw})
    assert not thread.needs_reply and drafts(db) == [] and db.query(m.Quote).count() == 0


def test_triage_off_only_stores(db):
    agent_config.save(db, "triage", mode_="off")
    thread = take_in(db, text=REQUEST)
    assert thread.needs_reply and thread.quote_id is None and thread.summary is None


def test_a_persons_category_stays(db, client):
    thread = take_in(db, ref="<a@acme.com>", text="Hello there")
    client.patch(f"/api/v1/threads/{thread.id}", json={"category": "customs"})
    db.expire_all()
    take_in(db, ref="<b@acme.com>", reply_to="<a@acme.com>", text=REQUEST)
    assert thread.category == "customs"


def test_mail_survives_when_reading_it_fails(db, scoped, monkeypatch):
    def explode(*a, **k):
        raise RuntimeError("boom")

    monkeypatch.setattr(intake.extract, "read_mail", explode)
    thread = take_in(db, text=REQUEST, process=False)
    intake.process_safely(db, thread, thread.messages[0])
    with SessionLocal() as fresh:
        stored = fresh.query(m.Message).one()
        assert "ceramic" in stored.body_text and stored.thread.needs_reply
    # It was noted, so it is not tried for ever.
    thread.messages[0].created_at = utcnow() - timedelta(minutes=10)
    db.commit()
    assert intake.retry_unprocessed(db) == 0


def test_mail_stored_before_a_crash_is_read_later(db):
    thread = take_in(db, text=REQUEST, process=False)
    thread.messages[0].created_at = utcnow() - timedelta(minutes=10)
    db.commit()
    assert intake.retry_unprocessed(db) == 1
    db.expire_all()
    assert thread.quote_id


# --- Fraud ------------------------------------------------------------------------------------------


def warned(db, **kw):
    return {w["kind"] for w in fraud.check(db, parser.parse(make_mail(**kw)))}


def test_fraud_warnings(db):
    vendor(db)
    assert warned(db, sender="rates@gulfIine.com") == {"lookalike_domain"}
    assert warned(db, sender="rates@gulf-line.com") == {"lookalike_domain"}
    assert warned(db, sender="rates@gulfline.com") == set()
    assert warned(db, sender="omar@acme.com", text=REQUEST) == set()
    changed = "Please note our bank details have changed. Use the new account for the payment of the invoice."
    assert "bank_change" in warned(db, sender="rates@gulfline.com", text=changed)
    assert warned(db, headers={"Reply-To": "omar@somewhere-else.com"}) == {"reply_to_mismatch"}


def test_a_warning_keeps_agents_waiting(db):
    vendor(db)
    agent_config.save(db, "intake", mode_="auto")
    thread = take_in(
        db, headers={"Reply-To": "omar@elsewhere.net"}, text="Please quote sea freight Shanghai to Jeddah."
    )
    assert thread.warnings and "warning" in event_verbs(db, thread)
    assert all(d.status == "pending" for d in drafts(db))


# --- Reading the mailbox ------------------------------------------------------------------------------


@pytest.fixture
def imap(db):
    with imap_server() as (box, port):
        settings_store.save_mailbox(db, email_address=US, password=None, imap_server="localhost", imap_port=port)
        db.commit()
        yield box


def test_sync_reads_marks_and_repeats_safely(db, scoped, imap):
    old = imap.add(make_mail(ref="<old@x>", subject="read long ago"), seen=True)
    new = imap.add(make_mail(ref="<new@acme.com>", text=REQUEST))
    assert sync.sync_mailbox() == 1
    assert imap.seen(new) and imap.seen(old)
    assert db.query(m.Message).one().message_ref == "<new@acme.com>" and db.query(m.Quote).count() == 1
    # Read on a phone before we looked: still ours to pick up.
    imap.add(make_mail(ref="<phone@acme.com>"), seen=True)
    assert sync.sync_mailbox() == 1
    assert sync.sync_mailbox() == 0


def test_sync_survives_a_dropped_connection(db, scoped, imap):
    for i in range(3):
        imap.add(make_mail(ref=f"<{i}@acme.com>", subject=f"mail {i}"))
    imap.drop_after_fetches = 1
    with pytest.raises(transport.MailboxError):
        sync.sync_mailbox()
    assert db.query(m.Message).count() == 1
    imap.drop_after_fetches = None
    assert sync.sync_mailbox() == 2


def test_one_mail_that_cannot_be_stored_does_not_block_the_rest(db, scoped, imap, monkeypatch):
    bad = imap.add(make_mail(ref="<bad@x>", subject="bad"))
    good = imap.add(make_mail(ref="<good@x>", subject="good"))
    real, tried = sync.ingest, []

    def ingest(db, mail, source="mailbox"):
        if mail.subject == "bad":
            tried.append(1)
            raise RuntimeError("no")
        return real(db, mail, source)

    monkeypatch.setattr(sync, "ingest", ingest)
    for _ in range(5):
        sync.sync_mailbox()
    assert imap.seen(good) and not imap.seen(bad) and len(tried) == sync.MAX_TRIES


def test_replies_from_a_phone_come_from_the_sent_folder(db, scoped, imap):
    imap.add(make_mail(ref="<a@acme.com>"))
    sync.sync_mailbox()
    thread = db.query(m.Thread).one()
    imap.add(
        make_mail(sender=US, to="omar@acme.com", ref="<r@us>", reply_to="<a@acme.com>", text="Sure"), folder="Sent"
    )
    imap.add(make_mail(sender=US, to="mum@home.org", ref="<private@us>", text="Dinner?"), folder="Sent")
    sync.sync_mailbox()
    sync.sync_mailbox()
    db.expire_all()
    assert (thread.state, thread.needs_reply, thread.message_count) == ("waiting", False, 2)
    assert db.query(m.Message).count() == 2


def test_connection_problems_are_explained(db, imap):
    box = settings_store.mailbox(db)
    box.password = "wrong"
    ok, message = transport.test_connection(box)
    assert not ok and "password" in message.lower()


# --- Sending ----------------------------------------------------------------------------------------


@pytest.fixture
def smtp(db):
    with smtp_server() as (out, port):
        settings_store.save_mailbox(db, email_address=US, password=None, smtp_server="localhost", smtp_port=port)
        settings_store.save_company(
            db, settings_store.company(db).model_copy(update={"company_name": "Fortune Freight"})
        )
        db.commit()
        yield out


def test_a_reply_is_sent_and_filed(db, smtp, owner):
    thread = take_in(db, ref="<a@acme.com>", process=False)
    file = m.File(filename="rates.pdf", content_type="application/pdf", data=b"%PDF-1", size=6, source="user")
    db.add(file)
    db.commit()
    item = queued(db, thread=thread, user=owner, bcc=["boss@fortunepro.com"], file_ids=[file.id], body="Hé\n.\nBye <b>")
    assert sender.deliver_due(db) == 1
    ((to, raw),) = smtp.mails
    sent = parser.parse(raw)
    assert sorted(to) == ["boss@fortunepro.com", "omar@acme.com"] and b"boss@" not in raw
    assert (sent.in_reply_to, sent.from_name, sent.text.strip()) == (
        "<a@acme.com>",
        "Fortune Freight",
        "Hé\n.\nBye <b>",
    )
    assert "Bye &lt;b&gt;" in sent.html and [a.filename for a in sent.attachments] == ["rates.pdf"]
    db.expire_all()
    assert item.status == "sent" and item.sent_at
    message = thread.messages[-1]
    assert (message.direction, message.message_ref, message.source) == ("out", sent.message_ref, "user")
    assert [f.filename for f in message.files] == ["rates.pdf"]
    assert (thread.state, thread.needs_reply) == ("waiting", False)
    assert sender.deliver_due(db) == 0 and len(smtp.mails) == 1


def test_undo_wins_until_the_mail_is_claimed(db, smtp, owner):
    item = queued(db, user=owner)
    assert outbox.undo(db, item, owner)
    db.commit()
    assert sender.deliver_due(db) == 0
    item = queued(db, user=owner)
    assert sender._claim(db).id == item.id
    assert not outbox.undo(db, item, owner) and not outbox.dismiss(db, item, owner)
    assert smtp.mails == []


def test_nothing_leaves_before_its_time(db, smtp, owner):
    item = queued(db, user=owner)
    item.send_at = utcnow() + timedelta(seconds=30)
    db.commit()
    assert sender.deliver_due(db) == 0


@pytest.mark.parametrize("mode", ["refuse_rcpt", "refuse_data"])
def test_a_refused_mail_goes_back_to_a_person(db, smtp, owner, mode):
    thread = take_in(db, ref="<a@acme.com>", process=False)
    item = queued(db, thread=thread, user=owner)
    threads.mark_answered(thread)
    db.commit()
    smtp.mode = mode
    sender.deliver_due(db)
    assert item.status == "failed" and "may have been sent" not in item.error
    assert (thread.state, thread.needs_reply) == ("open", True)
    smtp.mode = "ok"
    assert outbox.approve(db, item, owner)
    item.send_at = utcnow()
    db.commit()
    sender.deliver_due(db)
    assert item.status == "sent"


def test_a_dropped_connection_is_never_retried(db, smtp, owner):
    item = queued(db, user=owner)
    smtp.mode = "drop_after_data"
    sender.deliver_due(db)
    assert item.status == "failed" and "may have been sent" in item.error
    sender.deliver_due(db)
    assert len(smtp.mails) == 1


def test_a_crash_while_sending_is_shown_not_repeated(db, smtp, owner):
    item = queued(db, user=owner)
    item.status = "sending"
    db.commit()
    sender.deliver_due(db)
    db.refresh(item)
    assert item.status == "sending"  # could still be busy
    db.execute(m.OutboxItem.__table__.update().values(updated_at=utcnow() - timedelta(minutes=6)))
    db.commit()
    sender.deliver_due(db)
    db.refresh(item)
    assert item.status == "failed" and "may have been sent" in item.error and smtp.mails == []


def test_a_sent_mail_never_looks_unsent(db, smtp, owner, monkeypatch):
    def explode(*a, **k):
        raise RuntimeError("database trouble")

    item = queued(db, user=owner)
    monkeypatch.setattr(sender, "_conversation", explode)
    sender.deliver_due(db)
    db.refresh(item)
    assert item.status == "sent" and len(smtp.mails) == 1


def test_one_refused_recipient_is_reported(db, smtp, owner):
    smtp.mode = "refuse_one"
    item = queued(db, user=owner, cc=["gone@acme.com"])
    sender.deliver_due(db)
    assert item.status == "sent" and "gone@acme.com" in item.error


def test_a_vendor_gets_their_own_conversation(db, smtp, owner):
    customer_thread, quote = sourcing_quote(db)
    gulf = vendor(db)
    request = asked(db, quote, gulf, ref=None, status="queued")
    kw = {"to": [gulf.email], "quote": quote, "partner": gulf, "rate_request": request, "user": owner}
    queued(db, kind="rate_request", **kw)
    sender.deliver_due(db)
    db.expire_all()
    ref = parser.parse(smtp.mails[0][1]).message_ref
    assert (request.status, request.message_ref) == ("sent", ref)
    thread = db.scalar(select(m.Thread).where(m.Thread.partner_id == gulf.id))
    assert thread.id != customer_thread.id and (thread.quote_id, thread.state) == (quote.id, "waiting")
    assert customer_thread.needs_reply

    queued(db, kind="rate_reminder", **kw)
    sender.deliver_due(db)
    db.expire_all()
    assert request.reminder_count == 1 and thread.message_count == 2
    assert parser.parse(smtp.mails[1][1]).in_reply_to == ref

    reply = take_in(db, sender="rates@gulfline.com", reply_to=ref, text="USD 1,850 all in")
    assert reply.id == thread.id and quote.offers


def test_a_newer_mail_from_them_keeps_the_conversation_open(db, smtp, owner):
    thread = take_in(db, ref="<a@acme.com>", process=False)
    queued(db, thread=thread, user=owner)
    take_in(db, ref="<b@acme.com>", reply_to="<a@acme.com>", text="One more thing", process=False)
    sender.deliver_due(db)
    db.expire_all()
    assert thread.needs_reply and thread.state == "open"


def test_agents_stop_when_events_overtake_them(db, smtp):
    _, quote = sourcing_quote(db)
    gulf = vendor(db)
    request = asked(db, quote, gulf)
    kw = {"author": "rate_chaser", "kind": "rate_reminder", "to": [gulf.email], "quote": quote}
    kw |= {"partner": gulf, "rate_request": request}
    item = queued(db, **kw)
    request.status = "answered"
    db.commit()
    sender.deliver_due(db)
    assert item.status == "dismissed" and "answered" in item.error
    request.status = "sent"
    item = queued(db, **kw)
    agent_config.save(db, "rate_chaser", mode_="off")
    db.commit()
    sender.deliver_due(db)
    assert item.status == "dismissed" and "switched off" in item.error and smtp.mails == []


def test_two_robots_cannot_keep_each_other_busy(db, smtp):
    thread = take_in(db, process=False)
    items = [queued(db, author="status_responder", kind="status_update", thread=thread) for _ in range(5)]
    sender.deliver_due(db)
    assert [i.status for i in items] == ["sent"] * 3 + ["pending"] * 2
    assert b"Auto-Submitted: auto-generated" in smtp.mails[0][1]


def test_without_a_mailbox(db, owner):
    settings_store.put(db, "mailbox", {})
    item = queued(db, user=owner)
    sender.deliver_due(db)
    assert (item.status, item.error) == ("failed", "Connect a mailbox in Settings first")


def test_header_injection_is_refused(db, smtp, owner):
    item = queued(db, user=owner, subject="Hi\r\nBcc: evil@x.com")
    sender.deliver_due(db)
    assert item.status == "failed" and smtp.mails == []


def test_console_mode_sends_nothing_and_logs_no_content(db, owner, monkeypatch, caplog):
    monkeypatch.setattr(settings, "mail_transport", "console")
    settings_store.put(db, "mailbox", {})
    item = queued(db, user=owner, body="the secret price")
    with caplog.at_level(logging.DEBUG):
        sender.deliver_due(db)
    assert item.status == "sent" and "secret price" not in caplog.text and "omar@acme.com" not in caplog.text
