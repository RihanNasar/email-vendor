"""A first version of a reply, for a person to read before it goes."""

import re
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import client, rules
from app.ai.extract import SAFETY, plain, wrap
from app.core.db import utcnow
from app.domain import settings_store
from app.domain.models import Message, Quote, Shipment, Thread
from app.domain.schemas import DraftOut

_SYSTEM = f"""You draft replies for a person at a freight and logistics company, who reads them before they are sent.

Write the body only: a greeting, the message, no sign-off and no subject. Short, friendly and professional, in plain
words, in the language they wrote in. No emojis, no markdown, no empty phrases.
Use only the facts below and the conversation. Never invent or guess prices, dates, availability, names or promises. When
something they ask for is not in the facts, say that you will check and come back to them.

{SAFETY}"""


_CHAT = """

This one goes over WhatsApp: one to three short sentences, no greeting line of its own and no line breaks for style."""


def _signature(db: Session) -> str:
    company = settings_store.company(db)
    lines = [company.signature_name, company.signature_title, company.company_name, company.phone]
    return "\n".join(["Kind regards,", *(x for x in lines if x)])


def _greeting(thread: Thread) -> str:
    name = (thread.contact_name or "").strip()
    return f"Hello {name}," if name and "@" not in name else "Hello,"


def _quote_facts(quote: Quote, *, for_vendor: bool) -> list[str]:
    """A vendor never learns who the customer is or what they pay, and a customer never learns our cost."""
    from app.services import links, quotes

    if for_vendor:
        facts = [f"Our request {quote.ref}: {links.lane(quote)}".rstrip(": ")]
        cargo = links.vendor_cargo(quote)
        facts += [f"{name}: {v}" for name in ("commodity", "equipment", "packages") if (v := getattr(cargo, name))]
        facts += [f"{name}: {v:g}" for name in ("weight_kg", "volume_cbm") if (v := getattr(cargo, name))]
        if quote.ready_on:
            facts.append(f"Cargo ready: {links.day(quote.ready_on)}")
        return facts
    facts = [f"Their request {quote.ref}: {links.lane(quote)}".rstrip(": ")]
    if quote.stage == "quoted" and quote.sell_total is not None:
        facts.append(f"The price we sent them: {links.money(quote.sell_currency, quote.sell_total)}")
        if quote.valid_until:
            facts.append(f"The price is valid until {links.day(quote.valid_until)}")
    elif quote.stage in ("new", "sourcing"):
        facts.append("We are still working on the price")
        if missing := quotes.missing_fields(quote):
            facts.append(f"We still need from them: {', '.join(m.replace('_', ' ') for m in missing)}")
    elif quote.stage in ("won", "lost"):
        facts.append(f"They {'accepted' if quote.stage == 'won' else 'did not go ahead with'} our price")
    return facts


def _shipment_facts(db: Session, shipment: Shipment, *, for_vendor: bool) -> list[str]:
    from app.services import shipments

    if for_vendor:
        return [f"Shipment {shipment.ref}: {shipments.route(shipment)}"]
    return shipments.status_email(db, shipment)[1].split("\n")[2:-2]


def facts_for(db: Session, thread: Thread) -> list[str]:
    for_vendor = thread.partner_id is not None
    facts = _quote_facts(thread.quote, for_vendor=for_vendor) if thread.quote else []
    return facts + (_shipment_facts(db, thread.shipment, for_vendor=for_vendor) if thread.shipment else [])


def _template(thread: Thread, instruction: str) -> str:
    """Without a model there is nobody to turn the instruction into prose, so it goes in as it was typed."""
    middle = instruction.strip()
    if not middle:
        about = f" about {thread.quote.ref}" if thread.quote and not thread.partner_id else ""
        what = "message" if thread.channel == "whatsapp" else "email"
        middle = f"Thank you for your {what}{about}. We are looking into it and will come back to you shortly."
    return f"{_greeting(thread)}\n\n{middle}"


def _invents_numbers(body: str, sources: str) -> bool:
    """Amounts and dates in a draft look checked. Any that we cannot trace back are not."""
    known = rules.numbers_in(sources)
    amounts = {m.amount for m in rules.find_money(body)}
    loose = {rules.parse_number(n) for n in re.findall(r"\d[\d.,]*\d|\d", body)}
    return bool(amounts - known) or bool({n for n in loose if n is not None and n >= 32} - known)


def _without_sign_off(body: str) -> str:
    end = re.search(
        r"\n\s*(?:kind |best |warm )?regards,?|\n\s*(?:yours )?sincerely,?|\n\s*(?:best|thanks|many thanks),\s*\n",
        body,
        re.I,
    )
    return (body[: end.start()] if end and len(body) - end.start() < 200 else body).strip()


def draft_reply(db: Session, thread: Thread, instruction: Optional[str] = None) -> DraftOut:
    from app.mail.parser import new_text

    instruction = (instruction or "").strip()[:2000]
    body = None
    if client.enabled():
        messages = db.scalars(
            select(Message)
            .where(Message.thread_id == thread.id)
            .order_by(Message.sent_at.desc(), Message.id.desc())
            .limit(6)
        ).all()
        talk = "\n\n".join(
            f"{'We' if m.direction == 'out' else m.from_name or m.from_email} wrote on {m.sent_at:%d %b %Y}:\n"
            f"{new_text(m.body_text, m.subject)[:4000]}"
            for m in reversed(messages)
        )
        facts = "\n".join(f"- {f}" for f in facts_for(db, thread) if f.strip()) or "- None on file"
        today = f"{utcnow():%A %d %B %Y}"
        wish = f"\n\nWhat the person wants to say:\n{instruction}" if instruction else ""
        body = client.complete_text(
            db,
            operation="draft_reply",
            system=_SYSTEM + (_CHAT if thread.channel == "whatsapp" else ""),
            user=f"Today is {today}.\nWe are writing to: {thread.contact_name or thread.contact_email}.\n\n"
            f"Facts:\n{facts}{wish}\n\nSubject: {thread.subject}\n\n{wrap(talk, 'conversation')}",
            thread_id=thread.id,
        )
        if body:
            body = _without_sign_off(body)
        if body and _invents_numbers(body, f"{facts}\n{instruction}\n{talk}\n{today}\n{thread.subject}"):
            body = None
    # Nobody signs a chat message.
    end = "" if thread.channel == "whatsapp" else f"\n\n{_signature(db)}"
    if body and len(plain(body)) >= 2:
        return DraftOut(body=f"{body}{end}", ai=True)
    return DraftOut(body=f"{_template(thread, instruction)}{end}", ai=False)
