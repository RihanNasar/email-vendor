"""From the mailbox into conversations. Storing comes first; understanding is intake.py's job."""

import logging
import re
from collections.abc import Callable
from datetime import timedelta
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import settings_store
from app.domain.events import SYSTEM, record
from app.domain.models import Event, Message, Partner, Quote, RateRequest, Shipment, Thread
from app.mail import fraud, parser, transport
from app.mail.parser import ParsedMail
from app.services import checks, customers, files, partners, threads

log = logging.getLogger(__name__)

MAX_FILES = 25
MAX_BODY = 300_000
MAX_TRIES = 3


# --- Whose mail is this? ---------------------------------------------------------------


def _is_colleague(address: str, own: str) -> bool:
    ours = customers.company_domain(own) if own else None
    return bool(own) and (address == own or (ours is not None and customers.company_domain(address) == ours))


def _other_side(mail: ParsedMail, own: str) -> tuple[str, Optional[str], Optional[str]]:
    """(direction, their address, their name)."""
    if not _is_colleague(mail.from_email, own):
        return "in", mail.from_email, mail.from_name
    outside = [a for a in (*mail.to, *mail.cc) if not _is_colleague(a, own)]
    if outside:
        return "out", outside[0], None
    # A web form on our own site writes as us and puts the visitor in Reply-To.
    if visitor := next((a for a in mail.reply_to if not _is_colleague(a, own)), None):
        return "in", visitor, mail.from_name
    return (
        ("out" if mail.from_email == own and own not in (*mail.to, *mail.cc) else "in"),
        mail.from_email,
        mail.from_name,
    )


# --- Finding the conversation ---------------------------------------------------------------


def _by_references(db: Session, mail: ParsedMail) -> tuple[Optional[Thread], Optional[RateRequest]]:
    refs = list(dict.fromkeys(r for r in [mail.in_reply_to, *reversed(mail.references)] if r))[:60]
    if refs:
        found = {m.message_ref: m for m in db.scalars(select(Message).where(Message.message_ref.in_(refs)))}
        asked = {r.message_ref: r for r in db.scalars(select(RateRequest).where(RateRequest.message_ref.in_(refs)))}
        for ref in refs:  # nearest first
            if ref in found:
                return found[ref].thread, asked.get(ref)
            if ref in asked:
                return None, asked[ref]
        # Their mail may arrive after ours that answers it, or after another one that quotes the same start.
        if thread := db.scalar(select(Thread).where(Thread.root_ref.in_(refs)).order_by(Thread.id).limit(1)):
            return thread, None
    if mail.message_ref:
        child = db.scalar(select(Message).where(Message.in_reply_to == mail.message_ref).order_by(Message.id).limit(1))
        if child:
            return child.thread, None
    return None, None


def _ask_thread(db: Session, request: RateRequest) -> Optional[Thread]:
    """Each vendor has their own conversation about a quote; the quote's own is the customer's."""
    return db.scalar(
        select(Thread)
        .where(Thread.quote_id == request.quote_id, Thread.partner_id == request.partner_id)
        .order_by(Thread.id.desc())
        .limit(1)
    )


def _same_party(address: Optional[str], *theirs: Optional[str]) -> bool:
    if not address:
        return False
    domain = customers.company_domain(address)
    return any(a and (a.lower() == address or (domain and customers.company_domain(a) == domain)) for a in theirs)


def _by_subject(
    db: Session, mail: ParsedMail, address: Optional[str], partner: Optional[Partner]
) -> tuple[Optional[Thread], Optional[RateRequest], Optional[Shipment]]:
    """Mail programs lose the References. The number in the subject also works, but anyone can type a number."""
    for ref in re.findall(r"\bQ-\d{3,10}\b", mail.subject.upper())[:3]:
        quote = db.scalar(select(Quote).where(Quote.ref == ref))
        if quote is None:
            continue
        if partner:
            request = next((r for r in quote.rate_requests if r.partner_id == partner.id), None)
            if request:
                return None, request, None
        elif quote.thread and _same_party(address, quote.contact_email, quote.customer and quote.customer.email):
            return quote.thread, None, None
    for ref in re.findall(r"\bS-\d{3,10}\b", mail.subject.upper())[:3]:
        shipment = db.scalar(select(Shipment).where(Shipment.ref == ref))
        if shipment is None:
            continue
        if partner and shipment.partner_id == partner.id:
            thread = db.scalar(
                select(Thread)
                .where(Thread.shipment_id == shipment.id, Thread.partner_id == partner.id)
                .order_by(Thread.id.desc())
                .limit(1)
            )
            return thread, None, shipment
        if _same_party(address, shipment.contact_email, shipment.customer and shipment.customer.email):
            thread = db.get(Thread, shipment.thread_id) if shipment.thread_id else None
            return thread, None, shipment
    return None, None, None


# --- Storing -----------------------------------------------------------------------------------


def _store_files(db: Session, mail: ParsedMail, message: Message) -> bool:
    """True when they attached something, not counting pictures that belong to the layout."""
    limit = settings.max_upload_mb * 1024 * 1024
    links = {"message_id": message.id}
    for a in mail.attachments[:MAX_FILES]:
        row = files.store(
            db,
            filename=a.filename.replace("\x00", ""),
            data=a.data,
            content_type=a.content_type,
            source="mailbox",
            content_id=(a.content_id or "")[:255] or None,
            inline=a.inline,
            **links,
        )
        if len(a.data) > limit:
            row.data = None  # stays in the mailbox and is fetched when somebody opens it
    left_out = len(mail.attachments) - MAX_FILES
    if left_out > 0:
        text = f"{left_out} more files are attached to this email. Open it in your mailbox to see them."
        record(db, "thread", message.thread_id, "files_left_out", text)
    db.flush()
    return any(not a.inline for a in mail.attachments)


def update_thread(
    db: Session, thread: Thread, message: Message, *, automatic: bool = False, bounce: bool = False
) -> None:
    """Whose turn it is after this message. Older mail that arrives late changes nothing."""
    thread.message_count = (thread.message_count or 0) + 1
    newest = thread.last_message_at is None or thread.message_count == 1 or message.sent_at >= thread.last_message_at
    if newest:
        thread.last_message_at = message.sent_at
        thread.preview = " ".join(parser.new_text(message.body_text[:20_000], message.subject).split())[:300]
    if message.direction == "out":
        thread.last_outbound_at = max(thread.last_outbound_at or message.sent_at, message.sent_at)
        if thread.last_inbound_at is None or message.sent_at >= thread.last_inbound_at:
            if thread.state != "spam":
                threads.mark_answered(thread)
        return
    answered = thread.last_outbound_at is not None and thread.last_outbound_at > message.sent_at
    if not automatic:
        thread.last_inbound_at = max(thread.last_inbound_at or message.sent_at, message.sent_at)
    thread.unread = True
    if thread.state == "spam" or answered:
        return
    if not automatic or bounce:
        thread.state, thread.snoozed_until = "open", None
    if not automatic:
        thread.needs_reply = True
        # Counted from the first mail they are waiting on, so a second "any news?" buys us no time.
        thread.reply_due_at = thread.reply_due_at or threads.reply_deadline(db, message.sent_at)


def ingest(db: Session, mail: ParsedMail, source: str = "mailbox") -> Optional[Thread]:
    """Store one mail. None when it is here already. Flushes; the caller commits."""
    ref = mail.ref[:500]
    if db.scalar(select(Message.id).where(Message.message_ref == ref)):
        return None
    try:
        with db.begin_nested():
            return _ingest(db, mail, ref, source)
    except IntegrityError:  # another process stored it a moment earlier
        if db.scalar(select(Message.id).where(Message.message_ref == ref)):
            return None
        raise


def _ingest(db: Session, mail: ParsedMail, ref: str, source: str) -> Thread:
    own = settings_store.mailbox(db).email_address.lower()
    direction, address, name = _other_side(mail, own)
    partner = partners.find_by_email(db, address) if address else None

    thread, request = _by_references(db, mail)
    shipment = None
    if thread is None and request is None:
        thread, request, shipment = _by_subject(db, mail, address, partner)
    if thread is None and request is not None:
        partner = partner or request.partner
        thread = _ask_thread(db, request)

    # A clock that is wrong on their side must not keep a conversation at the top for ever.
    sent_at = min(mail.sent_at, utcnow() + timedelta(minutes=5))
    contact = checks.fit(Thread, {"contact_email": address, "contact_name": name}, truncate=True)
    if thread is None:
        partner_id = partner.id if partner else None
        known = customers.find_by_email(db, address) if address and not partner else None
        thread = Thread(
            root_ref=(mail.references[0] if mail.references else ref)[:500],
            subject=mail.subject,
            partner_id=partner_id,
            customer_id=known.id if known else None,
            quote_id=request.quote_id if request else None,
            shipment_id=shipment.id if shipment else None,
            category="rate_reply" if request else "other",
            state="open",
            needs_reply=False,
            unread=direction == "in",
            warnings=[],
            message_count=0,
            last_message_at=sent_at,
            **contact,
        )
        db.add(thread)
    elif direction == "in":
        if thread.contact_email == contact["contact_email"]:
            thread.contact_name = contact["contact_name"] or thread.contact_name
        elif not thread.contact_email or parser.is_robot(thread.contact_email):
            thread.contact_email, thread.contact_name = contact["contact_email"], contact["contact_name"]
        if thread.partner_id is None and thread.customer_id is None and partner and thread.contact_email == address:
            thread.partner_id = partner.id

    message = Message(
        thread=thread,
        direction=direction,
        message_ref=ref,
        in_reply_to=(mail.in_reply_to or "")[:500] or None,
        to_emails=mail.to[:100],
        cc_emails=mail.cc[:100],
        subject=mail.subject,
        body_text=mail.text[:MAX_BODY],
        body_html=mail.html if mail.html and len(mail.html) <= 5 * MAX_BODY else None,
        sent_at=sent_at,
        source=source,
        **checks.fit(Message, {"from_name": mail.from_name, "from_email": mail.from_email}, truncate=True),
    )
    db.add(message)
    db.flush()
    if _store_files(db, mail, message):
        thread.has_files = True
    update_thread(db, thread, message, automatic=mail.auto_submitted, bounce=mail.bounce)
    if direction == "in":
        if mail.auto_submitted:
            text = (
                "This email could not be delivered"
                if mail.bounce
                else "Sent automatically, so nobody expects an answer"
            )
            record(db, "thread", thread.id, "automatic", text, SYSTEM, message_id=message.id, bounce=mail.bounce)
        found = fraud.check(db, mail)
        seen = {(w["kind"], w["message"]) for w in thread.warnings or []}
        if fresh := [w for w in found if (w["kind"], w["message"]) not in seen]:
            thread.warnings = [*(thread.warnings or []), *fresh]
            for warning in fresh:
                record(db, "thread", thread.id, "warning", warning["message"], SYSTEM, message_id=message.id)
    db.flush()
    return thread


def is_automatic(db: Session, message: Message) -> bool:
    events = db.scalars(
        select(Event).where(
            Event.entity_type == "thread", Event.entity_id == message.thread_id, Event.verb == "automatic"
        )
    )
    return any(e.data.get("message_id") == message.id for e in events)


# --- Reading the mailbox -------------------------------------------------------------------------


def _known(db: Session) -> Callable[[list[str]], set[str]]:
    def lookup(refs: list[str]) -> set[str]:
        found: set[str] = set()
        for i in range(0, len(refs), 500):
            found.update(db.scalars(select(Message.message_ref).where(Message.message_ref.in_(refs[i : i + 500]))))
        db.commit()  # no transaction stays open while the mailbox is slow
        return found

    return lookup


def _belongs_here(db: Session, mail: ParsedMail) -> bool:
    """From the Sent folder we only take what continues a conversation we have, not somebody's private mail."""
    thread = _by_references(db, mail)[0]
    if thread is None:
        return False
    # Some servers give our own mail a new Message-ID, so the copy looks like another one.
    window = timedelta(minutes=5)
    copy = select(Message.id).where(
        Message.thread_id == thread.id,
        Message.direction == "out",
        Message.source != "mailbox",
        Message.subject == mail.subject,
        Message.sent_at.between(mail.sent_at - window, mail.sent_at + window),
    )
    return db.scalar(copy.limit(1)) is None


def sync_mailbox(stop: Callable[[], bool] = lambda: False) -> int:
    """Fetch and process new mail. Returns how many were new. Raises transport.MailboxError."""
    from app.mail import intake

    count = 0
    with SessionLocal() as db:
        box = settings_store.mailbox(db)
        db.commit()
        for folder in ("inbox", "sent"):
            key = f"mailbox_cursor_{folder}"
            saved = settings_store.get(db, key) or {}
            if saved.get("mailbox") != box.source:
                saved = {}
            db.commit()
            cursor = transport.Cursor(
                saved.get("uidvalidity", ""),
                saved.get("last_uid", 0),
                saved.get("link", ""),
                saved.get("first", False),
                saved.get("seen_at", ""),
            )
            tries: dict[str, int] = dict(saved.get("tries") or {})
            skip = [uid if box.microsoft else int(uid) for uid, n in tries.items() if n >= MAX_TRIES]

            failed: list[int] = []

            def remember(cursor=cursor, tries=tries, key=key, failed=failed) -> None:
                value = {
                    "mailbox": box.source,
                    "link": cursor.link,
                    "first": cursor.first,
                    "seen_at": cursor.seen_at,
                    "uidvalidity": cursor.uidvalidity,
                    # Not past one that has to be tried again: somebody may have read it on a phone by then.
                    "last_uid": min([cursor.last_uid, *(uid - 1 for uid in failed)]),
                    "tries": dict(list(tries.items())[-200:]),
                }
                settings_store.put(db, key, value)
                db.commit()

            mails = transport.fetch_unseen(
                box,
                settings.max_emails_per_check,
                known=_known(db),
                cursor=cursor,
                skip=skip,
                again=tries,
                sent_folder=folder == "sent",
            )
            try:
                for fetched in mails:
                    if stop():
                        break
                    try:
                        mail = parser.parse(fetched.raw)
                        if folder == "sent" and not _belongs_here(db, mail):
                            db.rollback()
                            continue
                        thread = ingest(db, mail)
                        message_id = thread and db.scalar(
                            select(func.max(Message.id)).where(Message.thread_id == thread.id)
                        )
                        db.commit()
                    except Exception:
                        db.rollback()
                        log.exception("Could not store a mail")
                        tries[str(fetched.uid)] = tries.get(str(fetched.uid), 0) + 1
                        if tries[str(fetched.uid)] < MAX_TRIES and not box.microsoft:  # there tries is enough
                            failed.append(fetched.uid)
                        continue
                    tries.pop(str(fetched.uid), None)
                    fetched.mark_seen()
                    if thread is None:
                        continue
                    count += 1
                    message = db.get(Message, message_id)
                    if message and message.direction == "in":
                        intake.process_safely(db, thread, message)
            except transport.MailboxError:
                if folder == "inbox":
                    raise
                log.info("Could not read the Sent folder")
            finally:
                mails.close()
                db.rollback()
                remember()
    return count
