"""Signs that a mail is not from who it seems to be. Warnings are shown to a person; nothing is blocked."""

import re
import unicodedata
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import settings_store
from app.domain.models import Customer, Partner
from app.mail.parser import ParsedMail, new_text, tidy
from app.services.customers import FREE_MAIL

_SECOND_LEVEL = {"co", "com", "net", "org", "gov", "edu", "ac"}
_MONEY_WORDS = r"(?:accounts?|billing|finance|invoices?|invoicing|payments?|pay|remit|bank)"


def domain_of(address: str) -> str:
    return address.rsplit("@", 1)[-1].strip().lower().rstrip(".") if "@" in address else ""


def registered(domain: str) -> str:
    """mail.gulfline.com.sa -> gulfline.com.sa"""
    parts = domain.split(".")
    keep = 3 if len(parts) > 2 and len(parts[-1]) == 2 and parts[-2] in _SECOND_LEVEL else 2
    return ".".join(parts[-keep:])


def _name(domain: str) -> str:
    return registered(domain).split(".")[0]


# Letters from other alphabets that look the same, then digits and pairs that pass at a glance.
_TWINS = str.maketrans(
    {
        "\u0430": "a",
        "\u0441": "c",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0445": "x",
        "\u0443": "y",
        "\u0456": "i",
        "\u0458": "j",
        "\u0455": "s",
        "\u0501": "d",
        "\u051b": "q",
        "\u051d": "w",
        "\u04cf": "l",
        "\u03bf": "o",
        "\u03b1": "a",
        "\u03c1": "p",
        "\u03c4": "t",
        "\u03bd": "v",
        "0": "o",
        "1": "l",
        "3": "e",
        "5": "s",
    }
)


def _skeleton(name: str) -> str:
    if name.startswith("xn--"):
        try:
            name = name.encode("ascii").decode("idna")
        except UnicodeError:
            pass
    name = "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c))
    name = name.translate(_TWINS).replace("rn", "m").replace("vv", "w").replace("-", "")
    return name.replace("i", "l")


def _distance(a: str, b: str) -> int:
    """Edits between two names, counting swapped neighbours as one."""
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        older, before, row = before, row, [i]
        for j, y in enumerate(b, 1):
            best = min(before[j] + 1, row[j - 1] + 1, before[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, older[j - 2] + 1)
            row.append(best)
    return row[-1]


def _resembles(domain: str, known: str) -> bool:
    a, b = _name(domain), _name(known)
    if len(b) < 4:
        return False
    if a == b or _skeleton(a) == _skeleton(b):
        return True
    if re.fullmatch(rf"{re.escape(b)}-?{_MONEY_WORDS}|{_MONEY_WORDS}-?{re.escape(b)}", a):
        return True
    allowed = 2 if len(b) >= 9 else 1 if len(b) >= 5 else 0
    return abs(len(a) - len(b)) <= allowed and _distance(a, b) <= allowed


def known_domains(db: Session) -> dict[str, str]:
    """Company domain -> who that is, in words."""
    known: dict[str, str] = {}
    for name, email, domain in db.execute(select(Customer.name, Customer.email, Customer.domain)):
        for d in {domain or "", domain_of(email or "")}:
            if d and d not in FREE_MAIL:
                known[registered(d.lower())] = f"Your customer {name}"
    for company, email in db.execute(select(Partner.company, Partner.email)):
        d = domain_of(email)
        if d and d not in FREE_MAIL:
            known[registered(d)] = f"Your vendor {company}"
    ours = domain_of(settings_store.mailbox(db).email_address)
    if ours and ours not in FREE_MAIL:
        known[registered(ours)] = "Your own company"
    return known


def _lookalike(address: str, known: dict[str, str]) -> Optional[str]:
    domain = domain_of(address)
    if not domain or domain in FREE_MAIL or registered(domain) in known:
        return None
    for real, who in known.items():
        if _resembles(domain, real):
            return f"This address is {domain}. {who} writes from {real}."
    return None


_CHANGED = r"(?:new|changed?|chang(?:es|ing)|updated?|revised|different|switched|moved)"
_ACCOUNT = (
    r"(?:bank(?:ing)?(?: account)?(?: details?| information| info| account)?|(?:beneficiary|remittance|payment)"
    r" (?:account|bank|details|instructions)|account (?:details|number)|iban|swift(?: code)?)"
)
_BANK_CHANGE = re.compile(
    rf"\b{_CHANGED}\s+(?:(?:our|the|of|in|to|company|corporate|beneficiary)\s+){{0,3}}{_ACCOUNT}\b"
    rf"|\b{_ACCOUNT}\s+(?:\w+\s+){{0,3}}(?:changed|updated|revised|replaced|different)\b"
    r"|\b(?:pay|remit|transfer|send|settle|wire)\b[^.\n]{0,80}\b(?:new|different|another|updated) "
    r"(?:bank |beneficiary )?account\b"
    r"|\bno longer (?:use|using|accept)[^.\n]{0,40}\baccount\b",
    re.IGNORECASE,
)
_PAYMENT = re.compile(
    r"\b(?:invoices?|payments?|pay|remit(?:tance)?|transfers?|wire|swift|iban|beneficiary|outstanding|balance|settle"
    r"|settlement|due)\b",
    re.IGNORECASE,
)


def mentions_bank_change(text: str) -> bool:
    text = tidy(text)
    return bool(_BANK_CHANGE.search(text) and _PAYMENT.search(text))


def check(db: Session, mail: ParsedMail) -> list[dict]:
    warnings = []
    known = known_domains(db)
    if message := _lookalike(mail.from_email, known):
        warnings.append({"kind": "lookalike_domain", "message": f"{message} Check before you answer or pay."})
    if mentions_bank_change(f"{mail.subject}\n{new_text(mail.text, mail.subject)}"):
        warnings.append(
            {
                "kind": "bank_change",
                "message": "This email talks about changed bank details. Call them on a number you already have "
                "before you pay anything.",
            }
        )
    sender = registered(domain_of(mail.from_email))
    ours = registered(domain_of(settings_store.mailbox(db).email_address))
    others = [a for a in mail.reply_to if registered(domain_of(a)) not in (sender, ours)]
    # Newsletters and notifications do this all the time, and nobody answers those.
    if others and sender and not mail.auto_submitted and sender != ours:
        text = f"This email came from {sender}, but answers would go to {others[0]}."
        if hint := _lookalike(others[0], known):
            text += f" {hint}"
        warnings.append({"kind": "reply_to_mismatch", "message": text})
    return warnings
