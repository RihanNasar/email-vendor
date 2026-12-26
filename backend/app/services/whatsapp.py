"""WhatsApp as a second inbox, through WhatsApp Business (Cloud API).

Meta calls us for each message (api/whatsapp.py). It is written down at once and answered, so none gets lost when we are
busy. The worker then fetches the files, writes voice messages out, and puts it in a conversation. People send one thought
in five messages, so it is read as a whole once they have been quiet for a moment; from there on it is ordinary mail.

They only take free text within 24 hours of the other side's last message. After that a template they approved is needed.
"""

import hashlib
import hmac
import json
import logging
import mimetypes
import re
import secrets
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlsplit

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, undefer

from app.ai import client as ai
from app.core import outbound
from app.core.config import settings
from app.core.db import utcnow
from app.domain import channels
from app.domain.events import SYSTEM, record
from app.domain.models import (
    Connection,
    Incoming,
    Message,
    OutboxItem,
    Partner,
    Quote,
    RateRequest,
    Thread,
)

log = logging.getLogger(__name__)

KIND = "whatsapp_inbox"
GRAPH = "https://graph.facebook.com"
# Files come from here. The token goes along, so nowhere else.
MEDIA_HOSTS = (".fbsbx.com", ".facebook.com", ".whatsapp.net")
QUIET_SECONDS = 12
MAX_TRIES = 5
FREE_HOURS = 24
FINISHED_AFTER = timedelta(hours=12)
MAX_TEXT = 4096
MAX_IN_TEMPLATE = 900
KEEP_DAYS = 30
_FILES = ("image", "document", "audio", "voice", "video")
_IGNORED = ("reaction", "sticker", "system", "ephemeral", "request_welcome")


# --- Setting it up --------------------------------------------------------------------------------------


def new_hook() -> str:
    return secrets.token_urlsafe(24)


def hook_path(connection: Connection) -> str:
    return f"/api/v1/whatsapp/{connection.id}-{connection.config['hook']}"


def find(db: Session, hook: str) -> Optional[Connection]:
    """Whose address was called. The session then works for that company."""
    from app.services import links

    number, _, token = hook.partition("-")
    if not number.isdecimal() or len(number) > 9 or not token:
        return None
    query = select(Connection).where(Connection.id == int(number), Connection.kind == KIND, Connection.active.is_(True))
    row = links.open_link(db, query.options(undefer(Connection.secrets)))
    if row is None or not hmac.compare_digest(str(row.config.get("hook", "")).encode(), token.encode()):
        return None
    return row


def signed(app_secret: str, body: bytes, header: Optional[str]) -> bool:
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(f"sha256={expected}".encode(), (header or "").encode())


def _call(method: str, path: str, token: str, **more: Any) -> outbound.Answer:
    url = path if path.startswith("https://") else f"{GRAPH}/{settings.whatsapp_api_version}/{path}"
    headers = {"Authorization": f"Bearer {token}", **more.pop("headers", {})}
    return outbound.request(method, url, headers=headers, **more)


def _said(answer: outbound.Answer) -> tuple[int, str]:
    """(their code, their words)."""
    try:
        error = json.loads(answer.content)["error"]
        return int(error.get("code") or 0), " ".join(str(error.get("message") or "").split())[:200]
    except (ValueError, KeyError, TypeError, AttributeError):
        return 0, ""


def try_out(db: Session, connection: Connection, hidden: dict[str, str]) -> tuple[bool, str]:
    db.commit()
    try:
        answer = _call(
            "GET", f"{connection.config['phone_number_id']}?fields=display_phone_number,verified_name", hidden["token"]
        )
        if answer.status != 200:
            return False, f"WhatsApp did not accept this: {_said(answer)[1] or answer.status}"
        found = answer.json()
    except outbound.Unreachable as exc:
        return False, str(exc)
    except KeyError:
        return False, "The saved key can no longer be read. Fill it in again."
    number = str(found.get("display_phone_number") or "")
    if own := channels.digits(number):
        connection.config = {**connection.config, "own_number": own}
    heard = "" if connection.config.get("heard_at") else " Nothing has come in yet. Send this number a message to try."
    return True, f"Connected to {number or 'the number'}, {found.get('verified_name') or 'no name yet'}.{heard}"


# --- What Meta tells us ----------------------------------------------------------------------------------


def write_down(db: Session, connection: Connection, body: dict[str, Any]) -> int:
    """Commits. They repeat what they are not sure about, so the same message is written down once."""
    found: list[tuple[str, str, dict]] = []
    for entry in body.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            about = value.get("metadata") or {}
            if str(about.get("phone_number_id")) != connection.config.get("phone_number_id"):
                continue  # one app can serve several numbers, and each has a connection of its own
            if own := channels.digits(str(about.get("display_phone_number") or "")):
                if connection.config.get("own_number") != own:
                    connection.config = {**connection.config, "own_number": own}
            names = {str(c.get("wa_id")): (c.get("profile") or {}).get("name") for c in value.get("contacts") or []}
            for message in value.get("messages") or []:
                name = names.get(str(message.get("from")))
                found.append(("message", str(message.get("id")), {"message": message, "name": name}))
            for message in value.get("message_echoes") or []:  # written on the phone, in the WhatsApp Business app
                found.append(("echo", str(message.get("id")), {"message": message}))
            for status in value.get("statuses") or []:
                if status.get("status") == "failed":
                    found.append(("failed", f"{status.get('id')}:failed", {"status": status}))
    count = 0
    for kind, external_id, payload in found:
        known = select(Incoming.id).where(
            Incoming.connection_id == connection.id, Incoming.external_id == external_id[:255]
        )
        if db.scalar(known):
            continue
        try:
            with db.begin_nested():
                db.add(Incoming(connection_id=connection.id, external_id=external_id[:255], kind=kind, payload=payload))
        except IntegrityError:  # the same call twice at the same moment
            continue
        count += 1
    if count:
        connection.config = {**connection.config, "heard_at": utcnow().isoformat(timespec="seconds")}
    db.commit()
    return count


# --- From a call to a conversation ------------------------------------------------------------------------


class _Later(Exception):
    """Not now: their side is busy or the file is not there yet."""


def _fetch(token: str, media_id: str) -> tuple[bytes, str]:
    try:
        about = _call("GET", media_id, token)
        if about.status != 200:
            raise _Later(_said(about)[1])
        url = str(about.json().get("url") or "")
        host = urlsplit(url).hostname or ""
        if not host.endswith(MEDIA_HOSTS):
            raise _Later("The file is at an address we do not know")
        limit = settings.max_upload_mb * 1024 * 1024
        got = _call("GET", url, token, limit=limit, timeout=60)
    except outbound.Unreachable as exc:
        raise _Later(str(exc)) from exc
    if got.status != 200:
        raise _Later(f"The file could not be fetched ({got.status})")
    return got.content, str(about.json().get("mime_type") or "")


def _name(kind: str, given: Optional[str], content_type: str) -> str:
    if given:
        return given
    ending = {"audio/ogg": ".ogg", "image/jpeg": ".jpg"}.get(content_type) or mimetypes.guess_extension(content_type)
    word = {"image": "Photo", "video": "Video", "document": "Document"}.get(kind, "Voice message")
    return f"{word} from WhatsApp{ending or ''}"


def _plain(message: dict[str, Any]) -> Optional[str]:
    """What it says, without files. None for what needs no place in a conversation."""
    kind = message.get("type")
    inside = message.get(kind) if isinstance(message.get(kind), dict) else {}
    if kind in _IGNORED:
        return None
    if kind == "text":
        return str(inside.get("body") or "")
    if kind in _FILES:
        return str(inside.get("caption") or "")
    if kind == "button":
        return str(inside.get("text") or "")
    if kind == "interactive":
        answer = inside.get("button_reply") or inside.get("list_reply") or {}
        return " ".join(str(answer[k]) for k in ("title", "description") if answer.get(k))
    if kind == "location":
        place = ", ".join(str(inside[k]) for k in ("name", "address") if inside.get(k))
        return f"Location: {place or 'on the map'} ({inside.get('latitude')}, {inside.get('longitude')})"
    if kind == "contacts":
        people = message.get("contacts") or []
        said = [
            " ".join(
                [
                    (p.get("name") or {}).get("formatted_name") or "",
                    *(x.get("phone") or "" for x in p.get("phones") or []),
                ]
            )
            for p in people
        ]
        return f"Contact: {'; '.join(x.strip() for x in said)}"
    return "They sent something that cannot be shown here. Look in WhatsApp."


def _finished(thread: Thread) -> bool:
    """That matter is closed, so what they write now is about something else."""
    quiet = thread.last_message_at < utcnow() - FINISHED_AFTER
    decided = thread.quote is not None and thread.quote.stage in ("won", "lost") and thread.partner_id is None
    return quiet and (thread.state == "done" or decided)


def _conversation(
    db: Session, address: str, answers: Optional[str], partner: Optional[Partner], text: str
) -> tuple[Optional[Thread], Optional[RateRequest]]:
    """One chat holds everything somebody ever wrote to us. Which matter is this about?"""
    if answers:  # they held the message they answer to
        said = db.scalar(select(Message).where(Message.message_ref == answers))
        if said:
            return said.thread, None
    latest = (
        select(Thread)
        .where(Thread.contact_email == address, Thread.state != "spam")
        .order_by(Thread.last_message_at.desc(), Thread.id.desc())
    )
    if partner:
        from app.services.partners import OPEN_REQUEST

        waiting = db.scalars(
            select(RateRequest)
            .where(RateRequest.partner_id == partner.id, RateRequest.status.in_(OPEN_REQUEST))
            .join(Quote)
            .order_by(RateRequest.id.desc())
        ).all()
        named = [r for r in waiting if re.search(rf"\b{re.escape(r.quote.ref)}\b", text.upper())]
        request = named[0] if len(named) == 1 else waiting[0] if len(waiting) == 1 else None
        if request:
            return db.scalar(latest.where(Thread.quote_id == request.quote_id).limit(1)), request
        if waiting:  # several, and they did not say which: never guess a price onto the wrong one
            latest = latest.where(Thread.quote_id.is_(None))
    thread = db.scalar(latest.limit(1))
    return (None if thread is None or _finished(thread) else thread), None


def _store(db: Session, connection: Connection, row: Incoming, hidden: dict[str, str]) -> Optional[Message]:
    from app.mail import fraud
    from app.mail.sync import update_thread
    from app.services import checks, customers, files, partners

    message, out = row.payload["message"], row.kind == "echo"
    ref = str(message.get("id"))[:500]
    text = _plain(message)
    if text is None or db.scalar(select(Message.id).where(Message.message_ref == ref)):
        return None
    number = channels.digits(str(message.get("to" if out else "from") or ""))
    if number is None:
        connection.last_error = "Somebody wrote who hides their number. Answer them in WhatsApp itself."
        return None

    kind = message["type"]
    attached: Optional[tuple[str, str, bytes]] = None
    if kind in _FILES:
        inside = message.get(kind) or {}
        content_type = str(inside.get("mime_type") or "").split(";")[0].strip()
        db.commit()  # nothing stays locked while we wait for them
        try:
            data, _ = _fetch(hidden.get("token", ""), str(inside.get("id")))
            attached = (_name(kind, inside.get("filename"), content_type), content_type, data)
        except _Later as exc:
            if row.attempts + 1 < MAX_TRIES:
                raise
            log.warning("Gave up on a WhatsApp file: %s", exc)
            text = f"{text}\nThey sent a file that could not be fetched. Look in WhatsApp.".strip()
        if attached and kind in ("audio", "voice"):
            spoken = None if out else ai.transcribe(db, attached[2], attached[0])
            db.commit()
            text = f"Voice message: {spoken}" if spoken else "Voice message"

    address, own = channels.whatsapp_address(number), own_address(connection)
    name = row.payload.get("name")
    partner = partners.find_by_email(db, address)
    customer = None if partner else customers.find_by_email(db, address)
    answers = (message.get("context") or {}).get("id")
    thread, request = _conversation(db, address, answers, partner, text)
    try:
        sent_at = datetime.fromtimestamp(int(message["timestamp"]), UTC).replace(tzinfo=None)
    except (KeyError, ValueError, OverflowError):
        sent_at = utcnow()
    sent_at = min(sent_at, utcnow() + timedelta(minutes=5))
    who = name or (partner.contact_name or partner.company if partner else customer.contact_name if customer else None)
    if thread is None:
        thread = Thread(
            subject=f"{who or f'+{number}'} on WhatsApp",
            partner_id=partner.id if partner else None,
            customer_id=customer.id if customer else None,
            quote_id=request.quote_id if request else None,
            category="rate_reply" if request else "other",
            state="open",
            needs_reply=False,
            unread=not out,
            warnings=[],
            message_count=0,
            last_message_at=sent_at,
            contact_email=address,
            **checks.fit(Thread, {"contact_name": who}, truncate=True),
        )
        db.add(thread)
    elif who and not thread.contact_name:
        thread.contact_name = who[:255]
    stored = Message(
        thread=thread,
        direction="out" if out else "in",
        message_ref=ref,
        in_reply_to=str(answers)[:500] if answers else None,
        from_email=own if out else address,
        to_emails=[address if out else own],
        cc_emails=[],
        subject="",
        body_text=text.replace("\x00", ""),
        sent_at=sent_at,
        source="whatsapp",
        **checks.fit(Message, {"from_name": None if out else who}, truncate=True),
    )
    db.add(stored)
    db.flush()
    if attached:
        files.store(
            db,
            filename=attached[0].replace("\x00", ""),
            data=attached[2],
            content_type=attached[1],
            source="whatsapp",
            message_id=stored.id,
        )
        thread.has_files = True
    update_thread(db, thread, stored)
    if not out and fraud.mentions_bank_change(text):
        warning = (
            "This message talks about changed bank details. Call them on a number you already have before you pay "
            "anything."
        )
        if warning not in [w["message"] for w in thread.warnings or []]:
            thread.warnings = [*(thread.warnings or []), {"kind": "bank_change", "message": warning}]
            record(db, "thread", thread.id, "warning", warning, SYSTEM, message_id=stored.id)
    db.flush()
    return stored


def _undelivered(db: Session, row: Incoming) -> None:
    """They took it, and said later that it did not arrive."""
    from app.services import threads

    status = row.payload["status"]
    message = db.scalar(select(Message).where(Message.message_ref == str(status.get("id"))))
    if message is None:
        return
    errors = status.get("errors") or [{}]
    why = _explain(int(errors[0].get("code") or 0), str(errors[0].get("title") or ""))
    item = db.scalar(
        select(OutboxItem)
        .where(
            OutboxItem.thread_id == message.thread_id,
            OutboxItem.status == "sent",
            OutboxItem.body == message.body_text,
        )
        .order_by(OutboxItem.id.desc())
        .limit(1)
    )
    if item:
        item.status, item.error = "failed", why
    thread = message.thread
    threads.mark_unanswered(db, thread)
    thread.unread = True
    record(db, "thread", thread.id, "send_failed", f"Not delivered. {why}", SYSTEM, message_id=message.id)


def take_in(db: Session, keep_going: Callable[[], bool] = lambda: True) -> int:
    """Commits. Only the process that holds the worker's lease calls this."""
    from app.services import connections

    now, count = utcnow(), 0
    due = db.scalars(
        select(Incoming)
        .where(Incoming.status == "pending", or_(Incoming.next_try_at.is_(None), Incoming.next_try_at <= now))
        .order_by(Incoming.id)
        .limit(100)
    ).all()
    for row in due:
        if not keep_going():
            return count
        row_id = row.id
        try:
            connection = connections.get(db, row.connection_id)
            if row.kind == "failed":
                _undelivered(db, row)
                row.status = "done"
            else:
                message = _store(db, connection, row, connections.unlock(db, connection))
                row.message_id = message.id if message else None
                row.status = "stored" if message and message.direction == "in" else "done"
            row.error = None
            db.commit()
            count += 1
        except Exception as exc:
            if not isinstance(exc, _Later):
                log.exception("Could not take in a WhatsApp message")
            db.rollback()
            row = db.get(Incoming, row_id)
            row.attempts += 1
            row.error = str(exc) if isinstance(exc, _Later) else type(exc).__name__
            row.next_try_at = utcnow() + timedelta(seconds=15 * 2**row.attempts)
            if row.attempts >= MAX_TRIES:
                row.status = "failed"
                connections.get(db, row.connection_id).last_error = (
                    "A message could not be read. Look in WhatsApp for what came in around "
                    f"{row.created_at:%H:%M} UTC on {row.created_at.day} {row.created_at:%b}."
                )
            db.commit()
    _read(db, keep_going)
    _tidy(db)
    return count


def _read(db: Session, keep_going: Callable[[], bool]) -> None:
    """Everything they wrote since we last looked, as one mail."""
    from app.mail import intake

    waiting: dict[int, list[tuple[Incoming, Message]]] = defaultdict(list)
    rows = db.execute(
        select(Incoming, Message)
        .join(Message, Message.id == Incoming.message_id)
        .where(Incoming.status == "stored")
        .order_by(Message.sent_at, Message.id)
    ).all()
    for row, message in rows:
        waiting[message.thread_id].append((row, message))
    for thread_id, found in waiting.items():
        if max(r.created_at for r, _ in found) > utcnow() - timedelta(seconds=QUIET_SECONDS):
            continue  # still typing
        if not keep_going():
            return
        messages = [m for _, m in found]
        for row, _ in found:  # before reading: should that ever stop the program, it must not happen again and again
            row.status = "done"
        db.commit()
        intake.process_safely(db, db.get(Thread, thread_id), messages[-1], burst=messages)


def _tidy(db: Session) -> None:
    old = select(Incoming.id).where(
        Incoming.status.in_(("done", "failed")), Incoming.created_at < utcnow() - timedelta(days=KEEP_DAYS)
    )
    for row_id in db.scalars(old.limit(200)).all():
        db.delete(db.get(Incoming, row_id))
    db.commit()


# --- Writing to them ---------------------------------------------------------------------------------------


def own_address(connection: Connection) -> str:
    return channels.whatsapp_address(connection.config.get("own_number") or connection.config["phone_number_id"])


def connection_for(db: Session, address: str) -> Optional[Connection]:
    """The number they wrote to last, else our first."""
    rows = db.scalars(
        select(Connection)
        .where(Connection.kind == KIND, Connection.active.is_(True))
        .options(undefer(Connection.secrets))
        .order_by(Connection.id)
    ).all()
    if len(rows) > 1:
        last = db.scalar(
            select(Message.to_emails)
            .where(Message.from_email == address, Message.source == "whatsapp")
            .order_by(Message.sent_at.desc())
            .limit(1)
        )
        for row in rows:
            if own_address(row) in (last or []):
                return row
    return rows[0] if rows else None


def free_until(db: Session, address: Optional[str]) -> Optional[datetime]:
    """Until when they take ordinary text from us. None: they never wrote."""
    if not channels.number_in(address):
        return None
    last = db.scalar(
        select(func.max(Message.sent_at)).where(
            Message.from_email == address, Message.direction == "in", Message.source == "whatsapp"
        )
    )
    return last + timedelta(hours=FREE_HOURS) if last else None


def _explain(code: int, said: str) -> str:
    return {
        131026: "This number cannot get WhatsApp messages from us. It may not be on WhatsApp.",
        131047: "WhatsApp only lets us write freely for 24 hours after their last message.",
        131049: "WhatsApp held this back because they got too many business messages.",
        131050: "They have asked not to get messages from businesses.",
        132001: "WhatsApp does not know this message template. Check its name and language under Settings, Connections.",
        190: "The access token for WhatsApp has run out. Make a new one under Settings, Connections.",
    }.get(code, f"WhatsApp refused this{f': {said}' if said else ''}")


def _one_line(text: str) -> str:
    """A template takes no line breaks and not much text. The link is what must not be lost."""
    flat = " ".join(text.split())
    if len(flat) <= MAX_IN_TEMPLATE:
        return flat
    links = re.findall(r"https?://\S+", flat)
    end = f"... {links[0]}" if links else "..."
    return f"{flat[: MAX_IN_TEMPLATE - len(end)].rsplit(' ', 1)[0]}{end}"


def _pieces(text: str) -> list[str]:
    pieces, rest = [], text.strip()
    while len(rest) > MAX_TEXT:
        cut = max(rest.rfind("\n", 0, MAX_TEXT), rest.rfind(" ", 0, MAX_TEXT))
        cut = cut if cut > 0 else MAX_TEXT
        pieces.append(rest[:cut])
        rest = rest[cut:].lstrip()
    return [*pieces, rest] if rest else pieces


def _upload(config: dict[str, Any], token: str, name: str, content_type: str, data: bytes) -> str:
    from app.mail.transport import SendError

    edge = secrets.token_hex(16)
    safe = re.sub(r'["\r\n\\]', " ", name)
    kind = content_type if re.fullmatch(r"[\w.+-]+/[\w.+-]+", content_type or "") else "application/octet-stream"
    head = (
        f'--{edge}\r\nContent-Disposition: form-data; name="messaging_product"\r\n\r\nwhatsapp\r\n'
        f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{safe}"\r\nContent-Type: {kind}\r\n\r\n'
    )
    content = head.encode() + data + f"\r\n--{edge}--\r\n".encode()
    try:
        answer = _call(
            "POST",
            f"{config['phone_number_id']}/media",
            token,
            headers={"Content-Type": f"multipart/form-data; boundary={edge}"},
            content=content,
            timeout=90,
        )
        if answer.status == 200 and answer.json().get("id"):
            return str(answer.json()["id"])
    except outbound.Unreachable as exc:
        raise SendError(str(exc)) from exc
    raise SendError(f"“{name}” was not taken. {_explain(*_said(answer))}")


def send(db: Session, address: str, text: str, attachments: list[tuple[str, str, bytes]]):
    """Commits first. Raises transport.SendError; maybe_sent says that part of it may have left already."""
    from app.mail.transport import SendError, SendResult
    from app.services import connections

    connection = connection_for(db, address)
    if connection is None:
        raise SendError("Connect your WhatsApp number under Settings, Connections first")
    config, hidden = connection.config, connections.unlock(db, connection)
    own, until = own_address(connection), free_until(db, address)
    db.commit()
    token = hidden.get("token")
    if not token:
        raise SendError(
            "The saved key for WhatsApp can no longer be read. Fill it in again under Settings, Connections"
        )
    number = channels.number_in(address)
    to = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": number}
    bodies: list[dict[str, Any]] = []
    if until is None or until <= utcnow():
        if not config.get("template"):
            raise SendError(
                "WhatsApp only lets us write freely for 24 hours after their last message. Add an approved template under "
                "Settings, Connections, or write them an email."
            )
        if attachments:
            raise SendError(
                "Files can only be sent within 24 hours of their last message. Send the text alone, and the files once "
                "they answer."
            )
        value = {"type": "body", "parameters": [{"type": "text", "text": _one_line(text)}]}
        template = {"name": config["template"], "language": {"code": config.get("language") or "en"}}
        bodies.append({**to, "type": "template", "template": {**template, "components": [value]}})
    else:
        bodies += [{**to, "type": "text", "text": {"body": p, "preview_url": False}} for p in _pieces(text)]
        for name, content_type, data in attachments:  # all of them first: a file they refuse then stops everything
            media = _upload(config, token, name, content_type, data)
            bodies.append({**to, "type": "document", "document": {"id": media, "filename": name[:240]}})
    first = ""
    for body in bodies:
        try:
            answer = _call(
                "POST",
                f"{config['phone_number_id']}/messages",
                token,
                headers={"Content-Type": "application/json"},
                content=json.dumps(body, ensure_ascii=False).encode(),
            )
            sent = answer.json()["messages"][0]["id"] if answer.status == 200 else None
        except (outbound.Unreachable, KeyError, IndexError, TypeError) as exc:
            raise SendError(
                "WhatsApp did not answer clearly, so this may have been sent. Look in the chat before you try again.",
                maybe_sent=True,
            ) from exc
        if not sent:
            why = _explain(*_said(answer))
            if first:
                raise SendError(f"Only the first part was sent. {why}", maybe_sent=True)
            raise SendError(why)
        first = first or str(sent)
    return SendResult(first, [], b""), own
