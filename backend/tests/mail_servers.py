"""Small real servers on this machine: IMAP, SMTP and an OpenAI-compatible API."""

import json
import re
import socketserver
import threading
from contextlib import contextmanager
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASSWORD = "secret-app-password"


def make_mail(
    sender="Omar Hassan <omar@acme.com>",
    subject="Rates to Jeddah",
    text="Hello",
    *,
    to="us@fortunepro.com",
    ref=None,
    reply_to=None,
    references=(),
    files=(),
    headers=None,
    sent_at=None,
) -> bytes:
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = sender, to, subject
    mail["Date"] = format_datetime((sent_at or datetime.now(UTC)).replace(tzinfo=UTC))
    if ref:
        mail["Message-ID"] = ref
    if reply_to:
        mail["In-Reply-To"] = reply_to
    if references or reply_to:
        mail["References"] = " ".join([*references, *([reply_to] if reply_to else [])])
    for name, value in (headers or {}).items():
        mail[name] = value
    mail.set_content(text)
    for name, content_type, data in files:
        kind, sub = content_type.split("/")
        mail.add_attachment(data, maintype=kind, subtype=sub, filename=name)
    return mail.as_bytes()


class Box:
    """What the IMAP server holds."""

    def __init__(self):
        self.folders: dict[str, dict[int, list]] = {"INBOX": {}, "Sent": {}}  # uid -> [raw, flags]
        self.validity = 7
        self.drop_after_fetches: int | None = None
        self.logins = 0

    def add(self, raw: bytes, folder="INBOX", seen=False) -> int:
        uid = max(self.folders[folder], default=0) + 1
        self.folders[folder][uid] = [raw, {"\\Seen"} if seen else set()]
        return uid

    def seen(self, uid: int) -> bool:
        return "\\Seen" in self.folders["INBOX"][uid][1]


class _Imap(socketserver.StreamRequestHandler):
    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        box: Box = self.server.box
        folder = "INBOX"
        self.say("* OK ready")
        while line := self.rfile.readline():
            tag, _, rest = line.decode().strip().partition(" ")
            command, _, args = rest.partition(" ")
            command = command.upper()
            if command == "UID":
                command, _, args = args.partition(" ")
                command = "UID " + command.upper()
            if command == "CAPABILITY":
                self.say("* CAPABILITY IMAP4rev1")
            elif command == "LOGIN":
                box.logins += 1
                if PASSWORD not in args:
                    self.say(f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials")
                    continue
            elif command == "LIST":
                self.say('* LIST (\\HasNoChildren) "/" "INBOX"')
                self.say('* LIST (\\HasNoChildren \\Sent) "/" "Sent"')
            elif command in ("SELECT", "EXAMINE"):
                folder = args.split("(")[0].strip().strip('"')
                self.say(f"* {len(box.folders[folder])} EXISTS")
                self.say(f"* OK [UIDVALIDITY {box.validity}] ok")
            elif command == "UID SEARCH":
                mails = box.folders[folder]
                if args.startswith("UNSEEN"):
                    hits = [u for u, (_, flags) in mails.items() if "\\Seen" not in flags]
                elif args == "UID *":
                    hits = [max(mails)] if mails else []
                else:
                    first = int(re.match(r"UID (\d+):\*", args)[1])
                    hits = [u for u in mails if u >= first] or ([max(mails)] if mails else [])
                self.say("* SEARCH " + " ".join(map(str, hits)))
            elif command == "UID FETCH":
                uids, _, what = args.partition(" ")
                for i, uid in enumerate(int(u) for u in uids.split(",")):
                    raw = box.folders[folder][uid][0]
                    if "HEADER.FIELDS" in what:
                        found = re.search(rb"(?im)^Message-ID:.*$", raw)
                        body = (found[0].strip() if found else b"") + b"\r\n\r\n"
                        label = "BODY[HEADER.FIELDS (MESSAGE-ID)]"
                    else:
                        if box.drop_after_fetches is not None:
                            if box.drop_after_fetches == 0:
                                return
                            box.drop_after_fetches -= 1
                        body, label = raw, "BODY[]"
                    self.wfile.write(
                        f"* {i + 1} FETCH (UID {uid} {label} {{{len(body)}}}\r\n".encode() + body + b")\r\n"
                    )
            elif command == "UID STORE":
                box.folders[folder][int(args.split()[0])][1].add("\\Seen")
            elif command == "APPEND":
                size = int(re.search(r"\{(\d+)\}$", args)[1])
                self.say("+ go ahead")
                raw = self.rfile.read(size)
                self.rfile.readline()
                box.add(raw, args.split()[0].strip('"'), seen=True)
            elif command == "LOGOUT":
                self.say("* BYE")
                self.say(f"{tag} OK bye")
                return
            self.say(f"{tag} OK done")


class Outgoing:
    """What the SMTP server accepted. mode: ok, refuse_rcpt, refuse_data, drop_after_data, refuse_one."""

    def __init__(self):
        self.mails: list[tuple[list[str], bytes]] = []
        self.mode = "ok"
        self.on_mail = lambda: None


class _Smtp(socketserver.StreamRequestHandler):
    def say(self, line: str) -> None:
        self.wfile.write(line.encode() + b"\r\n")

    def handle(self):
        out: Outgoing = self.server.out
        to: list[str] = []
        self.say("220 ready")
        while line := self.rfile.readline():
            text = line.decode().strip()
            verb = text[:4].upper()
            if verb == "EHLO":
                self.say("250 local")
            elif verb == "RCPT":
                address = re.search(r"<(.*?)>", text)[1]
                if out.mode == "refuse_rcpt" or (out.mode == "refuse_one" and to):
                    self.say("550 No such user here")
                else:
                    to.append(address)
                    self.say("250 ok")
            elif verb == "DATA":
                self.say("354 go")
                data = b""
                while (part := self.rfile.readline()) not in (b".\r\n", b""):
                    data += part.removeprefix(b".")
                if out.mode == "drop_after_data":
                    out.mails.append((to, data))
                    return
                if out.mode == "refuse_data":
                    self.say("554 Looks like spam")
                    continue
                out.mails.append((to, data))
                out.on_mail()
                self.say("250 queued")
            elif verb == "QUIT":
                self.say("221 bye")
                return
            else:
                self.say("250 ok")


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


@contextmanager
def running(server):
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


@contextmanager
def imap_server():
    server = _Server(("localhost", 0), _Imap)
    server.box = Box()
    with running(server) as port:
        yield server.box, port


@contextmanager
def smtp_server():
    server = _Server(("localhost", 0), _Smtp)
    server.out = Outgoing()
    with running(server) as port:
        yield server.out, port


class FakeAI:
    """answers maps a schema name to a dict, a list of dicts to use up, or a function of the request."""

    def __init__(self):
        self.answers: dict = {}
        self.requests: list[dict] = []
        self.status = 200


@contextmanager
def ai_server():
    ai = FakeAI()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            ai.requests.append(request)
            schema = request.get("response_format", {}).get("json_schema", {})
            answer = ai.answers.get(schema.get("name", "text"))
            answer = answer(request) if callable(answer) else answer
            ok = ai.status == 200 and answer is not None and self.path.endswith("/chat/completions")
            content = answer if isinstance(answer, str) else json.dumps(answer)
            body = {
                "id": "x", "object": "chat.completion", "created": 0, "model": request["model"],
                "choices": [
                    {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}
                ],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
            } if ok else {"error": {"message": "no"}}  # fmt: skip
            data = json.dumps(body).encode()
            self.send_response(200 if ok else ai.status if ai.status != 200 else 400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    server = ThreadingHTTPServer(("localhost", 0), Handler)
    with running(server) as port:
        ai.url = f"http://localhost:{port}/v1"
        yield ai
