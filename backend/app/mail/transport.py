"""IMAP and SMTP, and the door to microsoft.py for mailboxes there. Only sync.py, sender.py and services/files.py may call this.

Every connection is built from the Mailbox it is given, so a change in Settings applies at once.
"""

import html as html_lib
import imaplib
import logging
import re
import smtplib
import socket
import ssl
from collections.abc import Callable, Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP as SMTP_POLICY
from email.utils import format_datetime, formataddr, localtime, make_msgid
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.domain import settings_store
from app.domain.models import File, Message
from app.domain.settings_store import Mailbox
from app.mail import microsoft, parser

log = logging.getLogger(__name__)

CONNECT_TIMEOUT = 20
SEND_TIMEOUT = 90  # a large attachment on a slow line
FETCH_TIMEOUT = 60
# How far back the first check of a mailbox looks. Older unread mail is left alone.
FIRST_SYNC_DAYS = 14
_LOCAL = {"localhost", "127.0.0.1", "::1"}
# These file a copy in Sent by themselves; appending ours would show every mail twice.
_KEEPS_OWN_SENT_COPY = ("gmail", "googlemail", "office365", "outlook")


class MailboxError(Exception):
    """The mailbox could not be used. The message is written for the person who owns it."""


class SendError(Exception):
    def __init__(self, message: str, *, maybe_sent: bool = False):
        super().__init__(message)
        self.maybe_sent = maybe_sent


# --- Explaining failures ----------------------------------------------------------------


def explain(exc: BaseException, host: str) -> str:
    detail = str(exc).lower()
    if isinstance(exc, smtplib.SMTPAuthenticationError) or (
        isinstance(exc, imaplib.IMAP4.error)
        and any(w in detail for w in ("auth", "login", "credential", "password", "invalid"))
    ):
        hint = (
            " Gmail needs an app password, not your normal one: create it at myaccount.google.com/apppasswords."
            if "gmail" in host
            else " Check the email address and password."
        )
        return f"{host} did not accept the login.{hint}"
    if isinstance(exc, socket.gaierror):
        return f"There is no mail server called {host}. Check the spelling."
    if isinstance(exc, ssl.SSLError):
        return f"Could not make a secure connection to {host}. Check the port number."
    if isinstance(exc, TimeoutError):
        return f"{host} did not answer in time. Check the server name and port, or try again in a moment."
    if isinstance(exc, ConnectionRefusedError):
        return f"{host} refused the connection. Check the port number."
    if isinstance(exc, smtplib.SMTPNotSupportedError):
        return f"{host} does not offer a secure login on this port. Try port 465 or 587."
    return f"Could not connect to {host}. Try again in a moment."


# --- Connections ------------------------------------------------------------------------


def _connect_imap(box: Mailbox, timeout: int = FETCH_TIMEOUT) -> imaplib.IMAP4:
    local = box.imap_server in _LOCAL
    if box.imap_port == 143 or (local and box.imap_port != 993):
        conn = imaplib.IMAP4(box.imap_server, box.imap_port, timeout=CONNECT_TIMEOUT)
        if "STARTTLS" in conn.capabilities:
            conn.starttls(ssl.create_default_context())
        elif not local:
            conn.shutdown()
            raise MailboxError(f"{box.imap_server} does not offer a secure connection on this port. Try port 993.")
    else:
        conn = imaplib.IMAP4_SSL(
            box.imap_server, box.imap_port, ssl_context=ssl.create_default_context(), timeout=CONNECT_TIMEOUT
        )
    try:
        conn.sock.settimeout(timeout)
        conn.login(box.email_address, box.password)
    except BaseException:
        conn.shutdown()
        raise
    return conn


@contextmanager
def _imap(box: Mailbox) -> Iterator[imaplib.IMAP4]:
    try:
        conn = _connect_imap(box)
    except (OSError, imaplib.IMAP4.error, UnicodeError) as exc:
        raise MailboxError(explain(exc, box.imap_server)) from exc
    try:
        yield conn
    finally:
        try:
            conn.logout()
        except Exception:  # already gone
            pass


class _Smtp(smtplib.SMTP):
    """Remembers whether the message body went out, to tell "not sent" from "maybe sent"."""

    body_started = False

    def data(self, msg):
        self.body_started = True
        return super().data(msg)


class _SmtpSsl(smtplib.SMTP_SSL):
    body_started = False

    def data(self, msg):
        self.body_started = True
        return super().data(msg)


def _connect_smtp(box: Mailbox) -> smtplib.SMTP:
    context = ssl.create_default_context()
    if box.smtp_port == 465:
        conn: smtplib.SMTP = _SmtpSsl(box.smtp_server, box.smtp_port, timeout=CONNECT_TIMEOUT, context=context)
    else:
        conn = _Smtp(box.smtp_server, box.smtp_port, timeout=CONNECT_TIMEOUT)
    try:
        conn.ehlo()
        if box.smtp_port != 465:
            if conn.has_extn("starttls"):
                conn.starttls(context=context)
                conn.ehlo()
            elif box.smtp_server not in _LOCAL:  # never send a password in the clear
                raise smtplib.SMTPNotSupportedError("no STARTTLS")
        if conn.has_extn("auth") or box.smtp_server not in _LOCAL:
            conn.login(box.email_address, box.password)
        conn.sock.settimeout(SEND_TIMEOUT)
    except BaseException:
        conn.close()
        raise
    return conn


def test_connection(box: Mailbox) -> tuple[bool, str]:
    if settings.mail_transport == "console":
        return True, "Demo mode: emails are recorded here but not really sent"
    if not box.connected:
        return False, "Sign in with Microsoft again" if box.microsoft else "Enter the email address and password"
    if box.microsoft:
        try:
            return True, microsoft.test(box)
        except microsoft.Problem as exc:
            return False, str(exc)
    try:
        with _imap(box) as conn:
            _select(conn, "INBOX", readonly=True)
    except MailboxError as exc:
        return False, f"Receiving mail does not work yet. {exc}"
    except (OSError, imaplib.IMAP4.error):
        return False, "Signed in, but could not open the inbox. Check that IMAP is turned on for this mailbox."
    try:
        _connect_smtp(box).quit()
    except (OSError, smtplib.SMTPException, UnicodeError) as exc:
        return False, f"Receiving works, but sending does not. {explain(exc, box.smtp_server)}"
    return True, "Connected. Sending and receiving both work."


# --- Receiving --------------------------------------------------------------------------


def _quote(name: str) -> str:
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _ok(result: tuple, what: str) -> list:
    status, data = result
    if status != "OK":
        raise imaplib.IMAP4.error(f"{what}: {status}")
    return data


def _select(conn: imaplib.IMAP4, folder: str, readonly: bool = False) -> None:
    _ok(conn.select(_quote(folder), readonly=readonly), "SELECT")


def _search(conn: imaplib.IMAP4, *criteria: str) -> list[int]:
    data = _ok(conn.uid("SEARCH", *criteria), "SEARCH")
    return sorted(int(u) for chunk in data if chunk for u in chunk.split())


def _fetch_bytes(conn: imaplib.IMAP4, uid: int) -> Optional[bytes]:
    # PEEK leaves the mail unread until we have stored it.
    for part in _ok(conn.uid("FETCH", str(uid), "(BODY.PEEK[])"), "FETCH"):
        if isinstance(part, tuple) and len(part) > 1:
            return part[1]
    return None


def _fetch_refs(conn: imaplib.IMAP4, uids: Sequence[int]) -> dict[int, str]:
    """uid -> Message-ID, without downloading the mail."""
    found: dict[int, str] = {}
    for start in range(0, len(uids), 100):
        chunk = ",".join(str(u) for u in uids[start : start + 100])
        data = _ok(conn.uid("FETCH", chunk, "(UID BODY.PEEK[HEADER.FIELDS (MESSAGE-ID)])"), "FETCH")
        for i, part in enumerate(data):
            if not isinstance(part, tuple):
                continue
            tail = data[i + 1] if i + 1 < len(data) and isinstance(data[i + 1], bytes) else b""
            uid = re.search(rb"UID (\d+)", part[0]) or re.search(rb"UID (\d+)", tail)
            ref = re.search(rb"<[^<>\s]+>", part[1])
            if uid and ref:
                found[int(uid.group(1))] = ref.group(0).decode("utf-8", "replace")
    return found


def _imap_day(moment) -> str:
    # Not strftime("%b"): IMAP wants English month names whatever the server's locale.
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{moment.day:02d}-{months[moment.month - 1]}-{moment.year}"


@dataclass
class Cursor:
    """Where the last check stopped, so mail that was already read on a phone is still picked up."""

    uidvalidity: str = ""
    last_uid: int = 0
    # Microsoft has a bookmark instead. first: still on the first look. seen_at: when we last got to the end.
    link: str = ""
    first: bool = False
    seen_at: str = ""


@dataclass
class Fetched:
    uid: int | str
    raw: bytes
    _mark: Callable[[], None] = field(repr=False, default=lambda: None)

    def mark_seen(self) -> None:
        """Only after the mail is committed."""
        self._mark()


def fetch_unseen(
    box: Mailbox,
    limit: int,
    *,
    known: Callable[[list[str]], set[str]] = lambda refs: set(),
    cursor: Optional[Cursor] = None,
    skip: Iterable[int | str] = (),
    again: Optional[dict[str, int]] = None,
    sent_folder: bool = False,
) -> Iterator[Fetched]:
    """New mail in the inbox, oldest first, one at a time. The connection stays open while you iterate.

    sent_folder: read the Sent folder instead, to see replies written on a phone. Starts from now.

    known: which of these Message-IDs are stored already. cursor is moved forward as mail is handed out.
    Call mark_seen() on each once it is committed; anything not marked comes back next time.
    again: for Microsoft, the ones that did not work last time. IMAP finds those by itself.
    """
    cursor = cursor if cursor is not None else Cursor()
    if box.microsoft:
        try:
            for uid, raw, seen in microsoft.fetch_new(
                box,
                limit,
                known=known,
                cursor=cursor,
                skip=[str(i) for i in skip],
                again=again if again is not None else {},
                sent_folder=sent_folder,
            ):
                yield Fetched(uid, raw, seen)
        except microsoft.Problem as exc:
            raise MailboxError(str(exc)) from exc
        return
    with _imap(box) as conn:
        try:
            folder = _sent_folders(conn)[:1] if sent_folder else ["INBOX"]
            if not folder:
                return
            _select(conn, folder[0], readonly=sent_folder)
            validity = conn.response("UIDVALIDITY")[1]
            validity = validity[0].decode() if validity and validity[0] else ""
            first_time = cursor.uidvalidity != validity or not (cursor.uidvalidity or cursor.last_uid)
            since = _imap_day(utcnow() - timedelta(days=FIRST_SYNC_DAYS))
            uids = set() if sent_folder else set(_search(conn, "UNSEEN", "SINCE", since))
            if first_time:
                everything = _search(conn, "UID", "*")  # "*" is the newest mail
                cursor.uidvalidity, cursor.last_uid = validity, max(everything, default=0)
            else:
                # "n:*" always returns at least the newest mail, even when its uid is below n.
                uids |= {u for u in _search(conn, "UID", f"{cursor.last_uid + 1}:*") if u > cursor.last_uid}
            candidates = sorted(uids - set(skip))
            refs = _fetch_refs(conn, candidates)
            stored = known(sorted(set(refs.values()))) if refs else set()

            def mark(uid: int) -> None:
                if sent_folder:
                    return
                try:
                    conn.uid("STORE", str(uid), "+FLAGS.SILENT", "(\\Seen)")
                except (OSError, imaplib.IMAP4.error):  # harmless: it is recognised next time
                    log.info("Could not mark a mail as read")

            handed_out = 0
            for uid in candidates:
                if refs.get(uid) in stored:
                    mark(uid)
                elif handed_out >= limit:
                    return
                elif (raw := _fetch_bytes(conn, uid)) is not None:
                    handed_out += 1
                    yield Fetched(uid, raw, lambda uid=uid: mark(uid))
                cursor.last_uid = max(cursor.last_uid, uid)
        except (OSError, imaplib.IMAP4.error) as exc:
            raise MailboxError("The connection to your mailbox was lost. Trying again shortly.") from exc


# --- Attachments that were never stored --------------------------------------------------


def _folders(conn: imaplib.IMAP4) -> list[tuple[str, str]]:
    """(flags, name) of every folder."""
    result = []
    for line in _ok(conn.list(), "LIST"):
        literal = None
        if isinstance(line, tuple):
            line, literal = line[0], line[1]
        if not line:
            continue
        match = re.match(rb'\((?P<flags>[^)]*)\) (?:"(?:\\.|[^"])*"|NIL) (?P<name>.*)', line)
        if match:
            name = literal if literal is not None else match["name"].strip()
            if name.startswith(b'"') and name.endswith(b'"'):
                name = re.sub(rb"\\(.)", rb"\1", name[1:-1])
            result.append((match["flags"].decode("ascii", "replace").lower(), name.decode("ascii", "replace")))
    return result


def _sent_folders(conn: imaplib.IMAP4) -> list[str]:
    folders = _folders(conn)
    names = [name for flags, name in folders if "\\sent" in flags]
    names += [n for _, n in folders if re.split(r"[./]", n)[-1].lower() in ("sent", "sent items", "sent messages")]
    return list(dict.fromkeys(names))


def is_real_ref(ref: Optional[str]) -> bool:
    """False for the stand-ins we made up for mail without a Message-ID."""
    return bool(ref) and not re.search(r"@(?:no-message-id|unreadable|legacy)>$", ref or "")


def fetch_attachment(db: Session, file: File) -> Optional[bytes]:
    """Reads a file back out of the mailbox. None when the mail or the file is gone."""
    box = settings_store.mailbox(db)
    message = db.get(Message, file.message_id) if file.message_id else None
    if message is None or not box.connected or settings.mail_transport == "console":
        return None
    if is_real_ref(message.message_ref):
        if re.search(r'["\\\x00-\x1f\x7f-\uffff]', message.message_ref):
            return None
        criteria = ("HEADER", "Message-ID", _quote(message.message_ref))
    elif re.fullmatch(r"[\x21-\x7e]+@[\x21-\x7e]+", message.from_email):
        # Old v1 rows do not know their Message-ID: look at what this person sent around that time.
        day = timedelta(days=1)
        criteria = (
            *("FROM", _quote(message.from_email)),
            *("SINCE", _imap_day(message.sent_at - day), "BEFORE", _imap_day(message.sent_at + 2 * day)),
        )
    else:
        return None
    wanted, content_id = file.filename.lower(), file.content_id

    def pick(raw: bytes) -> Optional[bytes]:
        same_name = [a for a in parser.parse(raw).attachments if a.filename.lower() == wanted]
        if len(same_name) > 1 and content_id:
            same_name = [a for a in same_name if a.content_id == content_id] or same_name
        return same_name[0].data if same_name else None

    if box.microsoft:
        try:
            found = microsoft.find(box, message.message_ref) if is_real_ref(message.message_ref) else []
        except microsoft.Problem as exc:
            log.warning("Could not fetch file %s from the mailbox: %s", file.id, exc)
            return None
        return next((data for raw in found if (data := pick(raw)) is not None), None)
    try:
        with _imap(box) as conn:
            archive = [name for flags, name in _folders(conn) if "\\all" in flags]
            for folder in ["INBOX", *archive]:
                _select(conn, folder, readonly=True)
                for uid in _search(conn, *criteria)[-10:]:
                    if (data := pick(_fetch_bytes(conn, uid) or b"")) is not None:
                        return data
    except (MailboxError, OSError, imaplib.IMAP4.error) as exc:
        log.warning("Could not fetch file %s from the mailbox: %s", file.id, type(exc).__name__)
    return None


# --- Sending ----------------------------------------------------------------------------

Attachment = tuple[str, str, bytes]  # filename, content type, data
MAYBE_SENT = (
    "The connection dropped while sending, so this may have been sent. Check your Sent folder before trying again."
)
TOO_LARGE = "This email is too large for your mail server. Send fewer or smaller files."


@dataclass
class SendResult:
    message_ref: str
    refused: list[str]  # recipients the server turned down while accepting others
    raw: bytes


def _safe(value: str, what: str) -> str:
    """A line break in a header would let text from outside add headers of its own."""
    if re.search(r"[\r\n\x00]", value):
        raise SendError(f"The {what} contains a line break. Remove it and try again.")
    return value


def text_to_html(text: str) -> str:
    escaped = html_lib.escape(text)
    linked = re.sub(r"https?://[^\s<>]+[^\s<>.,;:!?)]", lambda m: f'<a href="{m[0]}">{m[0]}</a>', escaped)
    body = linked.replace("\r\n", "\n").replace("\n", "<br>\n")
    return f'<div style="font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.5">{body}</div>'


def new_ref(box: Mailbox) -> str:
    domain = box.email_address.rsplit("@", 1)[-1]
    return make_msgid(domain=domain if re.fullmatch(r"[A-Za-z0-9.-]+", domain) else "localhost")


def build(
    box: Mailbox,
    *,
    to: Sequence[str],
    cc: Sequence[str] = (),
    subject: str,
    text: str,
    html: Optional[str] = None,
    attachments: Sequence[Attachment] = (),
    in_reply_to: Optional[str] = None,
    references: Sequence[str] = (),
    message_ref: Optional[str] = None,
    from_name: str = "",
    automatic: bool = False,
) -> EmailMessage:
    message = EmailMessage(policy=SMTP_POLICY)
    message["From"] = formataddr((_safe(from_name, "company name"), _safe(box.email_address, "address")))
    message["To"] = ", ".join(_safe(a, "address") for a in to)
    if cc:
        message["Cc"] = ", ".join(_safe(a, "address") for a in cc)
    message["Subject"] = _safe(subject, "subject")
    message["Date"] = format_datetime(localtime())
    message["Message-ID"] = _safe(message_ref or new_ref(box), "reference")
    chain = [r for r in dict.fromkeys([*references, *([in_reply_to] if in_reply_to else [])]) if is_real_ref(r)]
    if in_reply_to and is_real_ref(in_reply_to):
        message["In-Reply-To"] = _safe(in_reply_to, "reference")
    if chain:
        message["References"] = " ".join(_safe(r, "reference") for r in chain[-15:])
    if automatic:
        # Tells out-of-office replies and other robots not to answer (RFC 3834).
        message["Auto-Submitted"] = "auto-generated"
    message.set_content(text)
    message.add_alternative(html or text_to_html(text), subtype="html")
    for name, content_type, data in attachments:
        kind, _, subtype = (content_type or "").partition("/")
        if not re.fullmatch(r"[\w.+-]+", kind) or not re.fullmatch(r"[\w.+-]+", subtype) or kind == "message":
            kind, subtype = "application", "octet-stream"
        filename = re.sub(r"[\r\n\x00]+", " ", name)
        message.add_attachment(data, maintype=kind, subtype=subtype, filename=filename)
    return message


def _refusal(code: int, reply: object, who: str = "") -> str:
    said = reply.decode("utf-8", "replace") if isinstance(reply, bytes) else str(reply)
    if code == 552 or "too large" in said.lower() or "size" in said.lower():
        return TOO_LARGE
    said = re.sub(r"\s+", " ", said)[:200]
    if who:
        return f"The mail server does not accept {who}: {said}"
    return f"The mail server refused this email: {said}"


def send(
    box: Mailbox, *, to: Sequence[str], cc: Sequence[str] = (), bcc: Sequence[str] = (), subject: str, text: str, **more
) -> SendResult:
    """Raises SendError; maybe_sent says whether trying again could deliver it twice. more: see build()."""
    recipients = list(dict.fromkeys(a.strip() for a in [*to, *cc, *bcc] if a.strip()))
    if not recipients:
        raise SendError("This email has no recipient")
    for address in recipients:
        _safe(address, "address")
    try:
        message = build(box, to=to, cc=cc, subject=subject, text=text, **more)
        raw = message.as_bytes()
    except (ValueError, LookupError, UnicodeError) as exc:
        raise SendError("This email could not be put together. Check the addresses and the subject.") from exc
    ref = str(message["Message-ID"])

    if settings.mail_transport == "console":
        log.info("Demo mode, not sent: %s recipient(s), subject %r", len(recipients), subject)
        return SendResult(ref, [], raw)

    if box.microsoft:
        hidden = [a for a in recipients if a in {x.strip() for x in bcc}]
        slim = {**more, "attachments": ()}
        try:
            left_as = microsoft.send(
                box,
                raw,
                bcc=hidden,
                build_without_files=lambda: build(box, to=to, cc=cc, subject=subject, text=text, **slim).as_bytes(),
                files=more.get("attachments") or (),
            )
        except microsoft.Problem as exc:
            if exc.code == "maybe_sent":
                raise SendError(MAYBE_SENT, maybe_sent=True) from exc
            if exc.status == 413 or exc.code == "ErrorMessageSizeExceeded":
                raise SendError(TOO_LARGE) from exc
            raise SendError(str(exc)) from exc
        return SendResult(left_as or ref, [], raw)

    try:
        conn = _connect_smtp(box)
    except (OSError, smtplib.SMTPException, UnicodeError) as exc:
        raise SendError(explain(exc, box.smtp_server)) from exc
    try:
        refused = conn.send_message(message, from_addr=box.email_address, to_addrs=recipients)
    except smtplib.SMTPRecipientsRefused as exc:
        address, (code, reply) = next(iter(exc.recipients.items()))
        raise SendError(_refusal(code, reply, address)) from exc
    except smtplib.SMTPResponseException as exc:  # a clear answer from the server: no
        raise SendError(_refusal(exc.smtp_code, exc.smtp_error)) from exc
    except smtplib.SMTPNotSupportedError as exc:
        raise SendError("Your mail server cannot send to addresses with special characters.") from exc
    except (OSError, smtplib.SMTPException, UnicodeError, ValueError) as exc:
        if getattr(conn, "body_started", False):
            raise SendError(MAYBE_SENT, maybe_sent=True) from exc
        raise SendError(explain(exc, box.smtp_server)) from exc
    finally:
        try:
            conn.quit()
        except Exception:  # the mail is already accepted; a rude goodbye changes nothing
            conn.close()
    return SendResult(ref, list(refused or {}), raw)


def save_to_sent(box: Mailbox, raw: bytes) -> bool:
    """Best effort: a copy in the Sent folder, for providers that do not keep one themselves."""
    if settings.mail_transport == "console" or not box.connected or box.microsoft:
        return False
    if any(name in f"{box.smtp_server} {box.imap_server}".lower() for name in _KEEPS_OWN_SENT_COPY):
        return False
    try:
        with _imap(box) as conn:
            for name in dict.fromkeys([*_sent_folders(conn), "INBOX.Sent", "Sent"]):
                try:
                    if conn.append(_quote(name), "(\\Seen)", None, raw)[0] == "OK":
                        return True
                except imaplib.IMAP4.error:
                    continue
    except Exception as exc:
        log.info("Could not save a copy in Sent: %s", type(exc).__name__)
    return False
