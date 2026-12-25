"""Raw email in, ParsedMail out. Never raises: a mail we cannot read fully is still a mail someone sent us."""

import hashlib
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from email import message_from_bytes
from email.header import decode_header
from email.message import Message as RawMessage
from email.utils import getaddresses, parsedate_to_datetime
from typing import Optional
from urllib.parse import unquote

import html2text

from app.core.db import to_naive_utc, utcnow

log = logging.getLogger(__name__)

MAX_TEXT = 500_000  # characters of body kept; longer ones are pasted logs or attacks
_DOCUMENT_TYPES = ("application/", "text/csv")

Address = tuple[str, str]  # name, address


@dataclass
class ParsedAttachment:
    filename: str
    content_type: str
    data: bytes
    content_id: Optional[str] = None
    inline: bool = False  # part of the HTML (a logo, a pasted picture), not something they attached


@dataclass
class ParsedMail:
    from_email: str
    from_name: Optional[str] = None
    message_ref: Optional[str] = None
    in_reply_to: Optional[str] = None
    references: list[str] = field(default_factory=list)
    reply_to: list[str] = field(default_factory=list)
    to: list[str] = field(default_factory=list)
    cc: list[str] = field(default_factory=list)
    subject: str = ""
    text: str = ""
    html: Optional[str] = None
    sent_at: datetime = field(default_factory=utcnow)
    attachments: list[ParsedAttachment] = field(default_factory=list)
    # Newsletters, notifications, out-of-office replies, bounces. Never answered by an agent.
    auto_submitted: bool = False
    bounce: bool = False

    @property
    def ref(self) -> str:
        """The Message-ID, or a stable stand-in so the same mail is still recognised next time."""
        if self.message_ref:
            return self.message_ref
        seed = "\n".join([self.from_email, self.sent_at.isoformat(), self.subject, self.text])
        return f"<{hashlib.sha256(seed.encode()).hexdigest()[:40]}@no-message-id>"


# --- Headers and charsets ---------------------------------------------------------------


def _clean(text: str) -> str:
    """PostgreSQL refuses NUL bytes, and lone surrogates cannot be encoded at all."""
    return text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8")


def _decode(data: bytes, charset: Optional[str]) -> str:
    charset = (charset or "").strip().strip("\"'").lower()
    # Senders label Windows text as Latin-1 and GB18030 as GB2312; the wider set reads both.
    charset = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "us-ascii": "", "gb2312": "gb18030", "gbk": "gb18030"}.get(
        charset, charset
    )
    for name in (charset, "utf-8", "cp1252"):
        if name:
            try:
                return data.decode(name)
            except (LookupError, UnicodeDecodeError, ValueError):
                continue
    return data.decode("latin-1")


def _raw(msg: RawMessage, name: str) -> list[str]:
    """Header values as sent. msg.get() mangles headers with unencoded 8-bit characters."""
    values = []
    for key, value in msg.raw_items():
        if key.lower() == name.lower():
            text = str(value)
            try:
                text = _decode(text.encode("ascii", "surrogateescape"), None)
            except UnicodeEncodeError:
                pass
            values.append(re.sub(r"[\r\n\t ]+", " ", text).strip())
    return values


def _decode_words(value: str) -> str:
    """=?UTF-8?B?...?= to text."""
    if "=?" not in value:
        return _clean(value)
    try:
        parts = [_decode(p, enc) if isinstance(p, bytes) else p for p, enc in decode_header(value)]
        return _clean(re.sub(r"[\r\n]+", " ", "".join(parts)))
    except Exception:  # broken base64 and friends: show it as it came
        return _clean(value)


def _header(msg: RawMessage, name: str) -> str:
    values = _raw(msg, name)
    return _decode_words(values[0]).strip() if values else ""


def _addresses(msg: RawMessage, name: str) -> list[Address]:
    values = _raw(msg, name)
    if not values:
        return []
    # Split before decoding: an encoded name may contain a comma.
    found = [(n, a) for n, a in getaddresses(values) if "@" in a]
    if not found:
        found = [(v.split("<")[0], a) for v in values for a in re.findall(r"[^\s<>,;\"'()]+@[^\s<>,;\"'()]+", v)]
    result = []
    for display, address in found:
        address = _clean(address).strip().strip("<>\"'").lower()[:255]
        if address and address not in (a for _, a in result):
            result.append((_decode_words(display).strip().strip("\"'").strip()[:255], address))
    return result


def _message_ids(msg: RawMessage, name: str) -> list[str]:
    text = " ".join(_raw(msg, name))
    ids = re.findall(r"<[^<>\s]+>", text)
    if not ids and name.lower() == "message-id" and text.strip():
        ids = [text.split()[0]]
    return [i for i in (_clean(i) for i in ids) if len(i) <= 500]


def _sent_at(msg: RawMessage) -> datetime:
    now = utcnow()
    for value in _raw(msg, "Date"):
        try:
            sent = to_naive_utc(parsedate_to_datetime(value))
        except (TypeError, ValueError, OverflowError, IndexError):
            continue
        # A sender whose clock is in the future would sit on top of the inbox for ever.
        if sent and datetime(1995, 1, 1) < sent:
            return min(sent, now)
    return now


# --- Body and attachments ---------------------------------------------------------------


def html_to_text(html: str) -> str:
    converter = html2text.HTML2Text()
    converter.body_width = 0
    converter.ignore_links = True
    converter.ignore_images = True
    converter.ignore_emphasis = True
    try:
        text = converter.handle(html)
    except Exception:
        text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", html))
    text = re.sub(r"\\([.\-+*_#()\[\]>|])", r"\1", text)  # Markdown escapes nobody typed
    return re.sub(r"\n[ \t]*(\n[ \t]*)+", "\n\n", text).strip()


def _payload(part: RawMessage) -> bytes:
    try:
        data = part.get_payload(decode=True)
    except Exception:
        data = None
    if isinstance(data, bytes):
        return data
    raw = part.get_payload()
    return raw.encode("utf-8", "replace") if isinstance(raw, str) else b""


def _filename(part: RawMessage) -> Optional[str]:
    try:
        name = part.get_filename()
    except Exception:
        name = None
    return _clean(re.sub(r"[\r\n]+", " ", _decode_words(name))).strip() or None if name else None


def _leaves(msg: RawMessage, depth: int = 0):
    """Every part except containers. An attached email stays one part instead of being unpacked."""
    if msg.get_content_maintype() == "multipart" and isinstance(msg.get_payload(), list) and depth < 20:
        for child in msg.get_payload():
            yield from _leaves(child, depth + 1)
    else:
        yield msg


def _attached_mail(part: RawMessage, content_type: str) -> tuple[Optional[RawMessage], bytes]:
    inner = part.get_payload()
    inner = inner[0] if isinstance(inner, list) and inner else None
    if inner is None:
        return None, _payload(part)
    try:
        return inner, inner.as_bytes()
    except Exception:
        return inner, str(inner).encode("utf-8", "replace")


def _read_parts(msg: RawMessage, mail: ParsedMail) -> None:
    texts: list[str] = []
    htmls: list[str] = []
    for part in _leaves(msg):
        kind = part.get_content_type()
        disposition = part.get_content_disposition() or ""
        name = _filename(part)
        if kind in ("message/delivery-status", "message/disposition-notification"):
            mail.auto_submitted = True
            mail.bounce = mail.bounce or kind.endswith("delivery-status")
            continue
        if kind in ("message/rfc822", "message/global", "text/rfc822-headers"):
            if kind == "text/rfc822-headers":
                inner = message_from_bytes(_payload(part))
                data = b""
            else:
                inner, data = _attached_mail(part, kind)
            if mail.bounce and inner is not None:
                # The bounced original names the conversation it belongs to.
                mail.references += [r for r in _message_ids(inner, "Message-ID") if r not in mail.references]
            if data:
                title = name or f"{(_header(inner, 'Subject') if inner is not None else '') or 'Attached email'}.eml"
                mail.attachments.append(ParsedAttachment(title.replace("/", "-"), "message/rfc822", data))
            continue
        if kind in ("text/plain", "text/html") and disposition != "attachment" and not name:
            text = _decode(_payload(part), part.get_content_charset())
            (htmls if kind == "text/html" else texts).append(_clean(text).replace("\r\n", "\n")[:MAX_TEXT])
            continue

        data = _payload(part)
        if not data:
            continue
        content_id = _clean(str(part.get("Content-ID") or "")).strip().strip("<>")[:255] or None
        if not name:
            if not content_id and disposition != "attachment" and not kind.startswith(("image/", *_DOCUMENT_TYPES)):
                continue
            name = f"attachment.{kind.split('/')[-1].split('+')[0]}"
        attachment = ParsedAttachment(name, kind, data, content_id)
        attachment.inline = kind.startswith("image/") and bool(content_id) and disposition != "attachment"
        mail.attachments.append(attachment)

    plain = "\n\n".join(t.strip("\n") for t in texts if t.strip())
    if len(htmls) == 1 or (htmls and not plain):
        mail.html = "\n".join(htmls)
    elif htmls:
        mail.html = max(htmls, key=len)
    if not plain and mail.html:
        plain = html_to_text(mail.html)
    mail.text = plain[:MAX_TEXT]

    # Outlook gives real attachments a Content-ID too; what the HTML points at is what counts.
    pointed_at = unquote(mail.html).lower() if mail.html else ""
    for attachment in mail.attachments:
        if attachment.content_id and attachment.content_type.startswith("image/"):
            if f"cid:{unquote(attachment.content_id).lower()}" in pointed_at:
                attachment.inline = True


# --- Is anyone there? -------------------------------------------------------------------

_ROBOT = re.compile(
    r"^(?:no[-_.]?reply|do[-_.]?not[-_.]?reply|donotreply|noreply[-_.+].*|.*[-_.+]noreply|mailer[-_.]?daemon|postmaster"
    r"|bounces?|bounces?[-_.+].*|notifications?|auto[-_.]?(?:reply|mailer|confirm)|newsletter|mailer)$"
)
_AUTO_SUBJECT = re.compile(
    r"^\s*(?:automatic reply|auto(?:matic)?[- ]?(?:reply|response)|out of (?:the )?office|undeliverable|delivery status "
    r"notification|mail delivery (?:failed|failure|subsystem)|returned mail|delivery (?:has )?failed|read:|"
    r"abwesenheitsnotiz|automatische antwort|réponse automatique|respuesta automática)\b",
    re.IGNORECASE,
)


def is_robot(address: str) -> bool:
    return bool(_ROBOT.match(address.split("@")[0].lower()))


def looks_automatic(address: str, subject: str) -> bool:
    return is_robot(address) or bool(_AUTO_SUBJECT.match(subject))


def _is_automatic(msg: RawMessage, mail: ParsedMail) -> bool:
    if looks_automatic(mail.from_email, mail.subject):
        return True
    if (_header(msg, "Auto-Submitted") or "no").split(";")[0].strip().lower() != "no":
        return True
    if any(_raw(msg, h) for h in ("X-Autoreply", "X-Autorespond", "X-Auto-Reply", "Feedback-ID")):
        return True
    if "<>" in "".join(_raw(msg, "Return-Path")).replace(" ", ""):
        return True
    # A shared address like quotes@company.com is often a Google Group, which stamps list headers on
    # mail that people wrote. Only treat list mail as bulk when nobody can post to the list.
    if _raw(msg, "X-Google-Group-Id") or _raw(msg, "List-Post"):
        return False
    precedence = _header(msg, "Precedence").lower()
    return precedence in ("bulk", "junk", "list", "auto_reply") or bool(_raw(msg, "List-Unsubscribe"))


# --- Entry points -----------------------------------------------------------------------


def parse(raw: bytes) -> ParsedMail:
    try:
        return _parse(raw)
    except Exception:
        log.exception("Could not parse an email of %s bytes", len(raw))
        digest = hashlib.sha256(raw).hexdigest()[:40]
        return ParsedMail(
            from_email="unknown@unknown.invalid",
            message_ref=f"<{digest}@unreadable>",
            subject="(This email could not be read)",
            text="This email arrived damaged. Open it in your mailbox to see it.",
        )


def _parse(raw: bytes) -> ParsedMail:
    msg = message_from_bytes(raw)
    senders = _addresses(msg, "From") or _addresses(msg, "Sender") or [("", "unknown@unknown.invalid")]
    ids = _message_ids(msg, "Message-ID")
    mail = ParsedMail(
        from_name=senders[0][0] or None,
        from_email=senders[0][1],
        message_ref=ids[0] if ids else None,
        references=_message_ids(msg, "References")[-50:],
        in_reply_to=next(iter(_message_ids(msg, "In-Reply-To")), None),
        reply_to=[a for _, a in _addresses(msg, "Reply-To")],
        to=[a for _, a in _addresses(msg, "To")],
        cc=[a for _, a in _addresses(msg, "Cc")],
        subject=_header(msg, "Subject")[:2000],
        sent_at=_sent_at(msg),
    )
    _read_parts(msg, mail)
    mail.auto_submitted = mail.auto_submitted or _is_automatic(msg, mail)
    mail.bounce = mail.bounce or mail.from_email.split("@")[0] in ("mailer-daemon", "postmaster")
    return mail


# --- Separating what is new from what is quoted --------------------------------------------

_WROTE = re.compile(
    r"^[ \t>]*(?:On\b[^\n]{4,200}(?:\n[^\n]{0,200})?\bwrote|Le\b[^\n]{4,200}\ba écrit|Am\b[^\n]{4,200}\bschrieb[^\n]{0,80}"
    r"|El\b[^\n]{4,200}\bescribió)[ \t]*:[ \t]*$",
    re.MULTILINE,
)
_HEADER_BLOCK = re.compile(
    r"^[ \t]*(?:-{2,}[ \t]*(?:Original (?:Message|Appointment)|Reply message)[ \t]*-{2,}[ \t]*"
    r"|_{10,}[ \t]*\n+[ \t]*\*?From:.*"
    r"|\*?From:\*?[^\n]+\n+(?:[^\n]*\n+){0,2}?[ \t]*\*?(?:Sent|Date):[^\n]+)$",
    re.MULTILINE | re.IGNORECASE,
)
_FORWARD = re.compile(r"^\s*(?:fwd?|wg|tr|rv|enc)\s*:", re.IGNORECASE)
_FORWARD_MARK = re.compile(
    r"^[ \t>]*(?:-{2,}[ \t]*Forwarded message|Begin forwarded message)", re.MULTILINE | re.IGNORECASE
)


def tidy(text: str) -> str:
    """Shortens long runs of blanks, which mean nothing and make pattern matching crawl."""
    text = re.sub(r"[ \t\u00a0]{4,}", "   ", text.replace("\r\n", "\n"))
    return re.sub(r"\n[ \t]*(?:\n[ \t]*){2,}", "\n\n", text)


def new_text(text: str, subject: str = "") -> str:
    """What this person wrote now, without the conversation quoted below it.

    A forwarded mail is kept whole: there the quoted part is the point. Answers typed between
    quoted lines are kept too.
    """
    text = tidy(text or "")
    if _FORWARD.match(subject) or _FORWARD_MARK.search(text):
        return re.sub(r"(?m)^[ \t]*(?:>[ \t]?)+", "", text).strip()
    if block := _HEADER_BLOCK.search(text):
        text = text[: block.start()]
    if wrote := _WROTE.search(text):
        rest = text[wrote.end() :]
        quoted_with_marks = re.search(r"(?m)^[ \t]*>", rest)
        text = text[: wrote.start()] + (rest if quoted_with_marks else "")
    lines = [line for line in text.split("\n") if not line.lstrip().startswith(">")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
