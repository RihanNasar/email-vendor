"""Microsoft 365 and Outlook.com mailboxes, through Microsoft Graph. Only transport.py and api/settings.py call this.

Microsoft no longer takes a password from mail programs, and many companies switch IMAP and SMTP off as well. So a
person signs in at Microsoft, and we keep the token that sign-in gives us, encrypted, never a password.

The answer comes back to the browser that asked, and only counts together with that person's own login here. If it came
to the server directly, someone could send the sign-in link to a stranger and end up reading the stranger's mail.
"""

import base64
import hashlib
import logging
import re
import secrets
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from datetime import datetime, timedelta
from typing import Any, Optional
from urllib.parse import quote, urlencode

import httpx
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.db import SessionLocal, utcnow
from app.domain import settings_store
from app.domain.settings_store import Mailbox

log = logging.getLogger(__name__)

LOGIN = "https://login.microsoftonline.com"
GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ("offline_access", "User.Read", "Mail.ReadWrite", "Mail.Send")
# For an address several people share. Personal accounts do not know these, so they are only asked for when needed.
SHARED_SCOPES = ("Mail.ReadWrite.Shared", "Mail.Send.Shared")
SIGN_IN_MINUTES = 15
FIRST_SYNC_DAYS = 14
TIMEOUT = 60
# A request may be 4 MB, and base64 makes everything a third larger.
WHOLE_MAIL = 2_500_000
CHUNK = 320 * 1024 * 10
IDS = 'IdType="ImmutableId"'  # else a mail gets another id when somebody files it in a folder

transport: Optional[httpx.BaseTransport] = None  # tests put theirs here
_tokens: dict[tuple, tuple[str, float]] = {}
_lock = threading.Lock()


class Problem(Exception):
    """The message is for the person who owns the mailbox. answered: Microsoft said no, so nothing happened."""

    def __init__(self, message: str, *, status: int = 0, code: str = "", answered: bool = True):
        super().__init__(message)
        self.status, self.code, self.answered = status, code, answered


def available() -> bool:
    return bool(settings.microsoft_client_id and settings.microsoft_client_secret)


def _client() -> httpx.Client:
    return httpx.Client(timeout=TIMEOUT, follow_redirects=False, transport=transport)


# --- Signing in ---------------------------------------------------------------------------------


def _redirect() -> str:
    return f"{settings.public_app_url.rstrip('/')}/connect/microsoft"


def _scope(shared: bool) -> str:
    return " ".join((*SCOPES, *(SHARED_SCOPES if shared else ())))


def approval_url(shared: bool) -> str:
    """For companies where only IT may allow a new app. Whoever opens it approves for everybody there."""
    wanted = " ".join(f"https://graph.microsoft.com/{x}" for x in _scope(shared).split() if x != "offline_access")
    query = {"client_id": settings.microsoft_client_id, "scope": wanted, "redirect_uri": _redirect()}
    return f"{LOGIN}/organizations/v2.0/adminconsent?{urlencode(query)}"


def _key(user_id: int) -> str:
    return f"microsoft_sign_in_{user_id}"


def start(db: Session, user_id: int, shared_address: Optional[str]) -> str:
    """Where to send the browser. What we need for the way back is kept here, never in the address."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    waiting = {
        "state": state,
        "verifier": settings_store.encrypt(db, verifier),
        "shared_address": (shared_address or "").strip().lower() or None,
        "until": (utcnow() + timedelta(minutes=SIGN_IN_MINUTES)).isoformat(),
    }
    settings_store.put(db, _key(user_id), waiting)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    query = {
        "client_id": settings.microsoft_client_id,
        "response_type": "code",
        "response_mode": "query",
        "redirect_uri": _redirect(),
        "scope": _scope(bool(shared_address)),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",  # people often have a private account open as well
    }
    return f"{LOGIN}/{quote(settings.microsoft_tenant)}/oauth2/v2.0/authorize?{urlencode(query)}"


def finish(db: Session, user_id: int, code: str, state: str) -> dict[str, Any]:
    """What to save as the mailbox. Commits, so that no lock is held while Microsoft thinks. Works once per start()."""
    waiting = settings_store.get(db, _key(user_id)) or {}
    settings_store.put(db, _key(user_id), {})
    db.commit()
    good = waiting.get("state") and secrets.compare_digest(waiting["state"].encode(), state.encode())
    if not good or datetime.fromisoformat(waiting["until"]) < utcnow():
        raise Problem("This sign-in took too long or was started somewhere else. Start again from Settings, Mailbox.")
    shared = waiting["shared_address"]
    answer = _token(
        {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": _redirect(),
            "code_verifier": settings_store.decrypt(db, waiting["verifier"]) or "",
            "scope": _scope(bool(shared)),
        }
    )
    if not answer.get("refresh_token"):
        raise Problem("Microsoft did not allow us to stay signed in. Start again, and accept what it asks.")
    granted = {x.rsplit("/", 1)[-1].lower() for x in str(answer.get("scope", "")).split()}
    needed = ("Mail.ReadWrite", "Mail.Send") + (SHARED_SCOPES if shared else ())
    if granted and any(x.lower() not in granted for x in needed):
        raise Problem("Purser may not read and send mail with this sign-in. Start again, and accept what it asks.")
    bearer = {"Authorization": f"Bearer {answer['access_token']}"}
    with _client() as client:
        me = _ask(client, "GET", f"{GRAPH}/me?$select=mail,userPrincipalName", headers=bearer).json()
        person = (me.get("mail") or me.get("userPrincipalName") or "").lower()
        if "@" not in person:
            raise Problem("This Microsoft account has no email address")
        if shared == person:
            shared = None
        try:
            _ask(client, "GET", f"{GRAPH}{_base(shared)}/mailFolders/inbox?$select=id", headers=bearer)
        except Problem as exc:
            if not exc.answered or not shared or exc.status not in (403, 404):
                raise
            raise Problem(
                f"{person} cannot open {shared}. In Microsoft 365, give this person Full Access and Send As for that "
                "mailbox. It can take an hour before that works."
            ) from exc
    return {"email_address": shared or person, "signed_in_as": person, "token": answer["refresh_token"]}


def _token(body: dict[str, str]) -> dict[str, Any]:
    body = {
        "client_id": settings.microsoft_client_id,
        "client_secret": settings.microsoft_client_secret,
        **body,
    }
    url = f"{LOGIN}/{quote(settings.microsoft_tenant)}/oauth2/v2.0/token"
    try:
        with _client() as client:
            answer = client.post(url, data=body)
            found = answer.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise Problem("Microsoft did not answer. Trying again shortly.", answered=False) from exc
    if answer.status_code == 200 and isinstance(found, dict) and found.get("access_token"):
        return found
    error = str(found.get("error", "")) if isinstance(found, dict) else ""
    log.warning("Microsoft refused a token: %s %s", answer.status_code, error)
    if error in ("invalid_grant", "interaction_required", "consent_required"):
        raise Problem("Microsoft has ended this sign-in. Sign in again under Settings, Mailbox.", code="signed_out")
    if error in ("invalid_client", "unauthorized_client"):
        raise Problem(
            "Microsoft does not accept this installation's own key. Whoever runs the server has to renew "
            "MICROSOFT_CLIENT_SECRET.",
            code=error,
        )
    raise Problem("Microsoft could not sign in just now. Trying again shortly.", answered=answer.status_code < 500)


def _access(box: Mailbox, *, fresh: bool = False) -> str:
    """Good for about an hour, and kept in memory only."""
    key = (box.workspace_id, box.email_address, box.signed_in_at)
    with _lock:
        token, until = _tokens.get(key, ("", 0.0))
    if token and not fresh and until > time.monotonic():
        return token
    answer = _token({"grant_type": "refresh_token", "refresh_token": box.token, "scope": _scope(box.shared)})
    with _lock:
        for old in [k for k, (_, end) in _tokens.items() if end < time.monotonic()]:
            del _tokens[old]
        _tokens[key] = (answer["access_token"], time.monotonic() + max(60, int(answer.get("expires_in", 3600)) - 300))
    if (new := answer.get("refresh_token")) and new != box.token:
        _keep(box, new)
    return answer["access_token"]


def _keep(box: Mailbox, token: str) -> None:
    """Each token lives 90 days from its last use, so the newest one is the one to have."""
    try:
        with SessionLocal() as db:
            tenancy.use(db, box.workspace_id)
            settings_store.save_token(db, token, signed_in_at=box.signed_in_at)
            db.commit()
    except Exception:  # the one we have still works
        log.warning("Could not save the new Microsoft token", exc_info=True)


# --- Asking Graph -------------------------------------------------------------------------------


def _base(shared: Optional[str]) -> str:
    return f"/users/{quote(shared, safe='@')}" if shared else "/me"


def _explain(status: int, code: str) -> str:
    if code in ("MailboxNotEnabledForRESTAPI", "MailboxNotSupportedForRESTAPI", "ErrorNonExistentMailbox"):
        return (
            "This account has no mailbox at Microsoft 365. It may lack a licence, or be on your company's own server."
        )
    if status == 401:
        return "Microsoft has ended this sign-in. Sign in again under Settings, Mailbox."
    if status == 403:
        return "Microsoft does not allow this mailbox to be used. Ask your IT team, or sign in again."
    if status == 429 or status >= 500:
        return "Microsoft is busy. Trying again shortly."
    return f"Microsoft refused this ({code or status})"


def _ask(client: httpx.Client, method: str, url: str, **more: Any) -> httpx.Response:
    try:
        answer = client.request(method, url, **more)
    except httpx.HTTPError as exc:
        raise Problem("Microsoft did not answer. Trying again shortly.", answered=False) from exc
    if answer.status_code < 400:
        return answer
    code = ""
    try:
        code = str(answer.json()["error"]["code"])
    except (ValueError, KeyError, TypeError):
        pass
    raise Problem(_explain(answer.status_code, code), status=answer.status_code, code=code)


class _Graph:
    """One mailbox, with one connection for several questions."""

    def __init__(self, box: Mailbox):
        self.box, self.client = box, _client()
        self.base = f"{GRAPH}{_base(box.email_address if box.shared else None)}"

    def __enter__(self) -> "_Graph":
        return self

    def __exit__(self, *_: object) -> None:
        self.client.close()

    def ask(self, method: str, path: str, *, headers: Optional[dict[str, str]] = None, **more: Any) -> httpx.Response:
        url = path if path.startswith("https://") else self.base + path
        if not url.startswith(GRAPH.rsplit("/", 1)[0] + "/"):
            raise Problem("Microsoft sent us to an address we do not know")  # the token goes along, so be strict
        for fresh in (False, True):
            sent = {"Prefer": IDS, **(headers or {}), "Authorization": f"Bearer {_access(self.box, fresh=fresh)}"}
            try:
                return _ask(self.client, method, url, headers=sent, **more)
            except Problem as exc:
                if exc.status != 401 or fresh:
                    raise
        raise AssertionError("unreachable")


def test(box: Mailbox) -> str:
    with _Graph(box) as graph:
        graph.ask("GET", "/mailFolders/inbox?$select=id")
    return f"Signed in as {box.signed_in_as}. The mailbox can be read, and mail goes out from {box.email_address}."


# --- Receiving ----------------------------------------------------------------------------------


def _when(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def fetch_new(
    box: Mailbox,
    limit: int,
    *,
    known: Callable[[list[str]], set[str]],
    cursor: Any,
    skip: Iterable[str],
    again: dict[str, int],
    sent_folder: bool,
) -> Iterator[tuple[str, bytes, Callable[[], None]]]:
    """(id, the mail, mark it as read). See transport.fetch_unseen for what is promised.

    Microsoft hands out a bookmark (cursor.link), and tells what came in since. A page counts as done only after all of
    it was handed out. again: mails that could not be stored last time; one that is gone is taken out.
    """
    folder, left_out = "sentitems" if sent_folder else "inbox", set(skip)

    def beginning(since: datetime) -> str:
        query = {"$select": "internetMessageId,isRead,isDraft", "$filter": f"receivedDateTime ge {_when(since)}"}
        return f"/mailFolders/{folder}/messages/delta?{urlencode(query, quote_via=quote)}"

    with _Graph(box) as graph:

        def read(mail_id: str) -> Optional[bytes]:
            try:
                return graph.ask("GET", f"/messages/{quote(mail_id, safe='')}/$value").content
            except Problem as exc:
                if exc.status == 404:  # moved or deleted in the meantime
                    return None
                raise

        def mark(mail_id: str) -> None:
            if sent_folder:
                return
            try:
                graph.ask("PATCH", f"/messages/{quote(mail_id, safe='')}", json={"isRead": True})
            except Problem:  # harmless: it is recognised next time
                log.info("Could not mark a mail as read")

        for mail_id in [i for i in again if i not in left_out]:
            if (raw := read(mail_id)) is None:
                again.pop(mail_id, None)
            else:
                yield mail_id, raw, lambda mail_id=mail_id: mark(mail_id)
            left_out.add(mail_id)

        if not cursor.link:
            # The first look takes what nobody has read yet. Older mail that was read is left alone.
            cursor.first = not sent_folder
            cursor.link = beginning(utcnow() - timedelta(days=0 if sent_folder else FIRST_SYNC_DAYS))
        started_over, handed_out = False, 0
        while True:
            try:
                page = graph.ask("GET", cursor.link, headers={"Prefer": f"{IDS}, odata.maxpagesize=100"}).json()
            except Problem as exc:
                if started_over or not (exc.status == 410 or "sync" in exc.code.lower()):
                    raise
                # The bookmark is too old. Look back a little further than our last visit; what we have is recognised.
                started_over = True
                if cursor.seen_at:
                    cursor.link = beginning(datetime.fromisoformat(cursor.seen_at) - timedelta(days=1))
                else:
                    cursor.link = beginning(utcnow() - timedelta(days=0 if sent_folder else FIRST_SYNC_DAYS))
                continue
            mails = [
                m
                for m in page.get("value", [])
                if "@removed" not in m
                and not m.get("isDraft")
                and m["id"] not in left_out
                and not (cursor.first and m.get("isRead"))
            ]
            refs = [m["internetMessageId"] for m in mails if m.get("internetMessageId")]
            stored = known(sorted(set(refs))) if refs else set()
            for mail in mails:
                if mail.get("internetMessageId") in stored:
                    continue
                if handed_out >= limit:
                    return
                if (raw := read(mail["id"])) is not None:
                    handed_out += 1
                    yield mail["id"], raw, lambda mail_id=mail["id"]: mark(mail_id)
            if following := page.get("@odata.nextLink"):
                cursor.link = following
                continue
            if bookmark := page.get("@odata.deltaLink"):
                cursor.link, cursor.first, cursor.seen_at = bookmark, False, utcnow().isoformat()
            return


def find(box: Mailbox, message_ref: str) -> list[bytes]:
    """A mail by its Message-ID, whatever folder it is in now."""
    query = {
        "$select": "id",
        "$top": "3",
        "$filter": "internetMessageId eq '{}'".format(message_ref.replace("'", "''")),
    }
    with _Graph(box) as graph:
        found = graph.ask("GET", f"/messages?{urlencode(query, quote_via=quote)}").json().get("value", [])
        return [graph.ask("GET", f"/messages/{quote(m['id'], safe='')}/$value").content for m in found]


# --- Sending ------------------------------------------------------------------------------------


def _attach(graph: _Graph, draft: str, name: str, content_type: str, data: bytes) -> None:
    kind = content_type if re.fullmatch(r"[\w.+-]+/[\w.+-]+", content_type or "") else "application/octet-stream"
    if len(data) < WHOLE_MAIL:
        graph.ask(
            "POST",
            f"/messages/{draft}/attachments",
            json={
                "@odata.type": "#microsoft.graph.fileAttachment",
                "name": name,
                "contentType": kind,
                "contentBytes": base64.b64encode(data).decode(),
            },
        )
        return
    item = {"attachmentType": "file", "name": name, "size": len(data), "contentType": kind}
    session = graph.ask("POST", f"/messages/{draft}/attachments/createUploadSession", json={"AttachmentItem": item})
    address = session.json()["uploadUrl"]
    for at in range(0, len(data), CHUNK):
        part = data[at : at + CHUNK]
        # The address itself is the key here. Our token must not go along.
        _ask(
            graph.client,
            "PUT",
            address,
            content=part,
            headers={
                "Content-Type": "application/octet-stream",
                "Content-Range": f"bytes {at}-{at + len(part) - 1}/{len(data)}",
            },
        )


def send(
    box: Mailbox, raw: bytes, *, bcc: Sequence[str], build_without_files: Callable[[], bytes], files: Sequence[tuple]
) -> str:
    """The Message-ID it really left with: Microsoft may give it another one, and their answer will name that one.

    First a draft, then send it. Until the last step nothing has left, so only that one can end in "maybe".
    """
    whole = len(raw) < WHOLE_MAIL
    with _Graph(box) as graph:
        body = base64.b64encode(raw if whole else build_without_files())
        made = graph.ask("POST", "/messages", content=body, headers={"Content-Type": "text/plain"}).json()
        draft = quote(made["id"], safe="")
        try:
            if bcc:
                hidden = [{"emailAddress": {"address": a}} for a in bcc]
                graph.ask("PATCH", f"/messages/{draft}", json={"bccRecipients": hidden})
            for name, content_type, data in () if whole else files:
                _attach(graph, draft, name, content_type, data)
        except BaseException:
            _discard(graph, draft)
            raise
        try:
            graph.ask("POST", f"/messages/{draft}/send", content=b"")
        except Problem as exc:
            if exc.answered and exc.status and exc.status < 500:
                _discard(graph, draft)
                raise
            raise Problem(str(exc), status=exc.status, code="maybe_sent", answered=False) from exc
        return str(made.get("internetMessageId") or "")


def _discard(graph: _Graph, draft: str) -> None:
    try:
        graph.ask("DELETE", f"/messages/{draft}")
    except Problem:
        log.info("A draft that was not sent stays in the mailbox")
