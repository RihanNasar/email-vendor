"""What the assistant may suggest doing. It never does any of it: a person presses a button, and only then does
carry_out() run, as that person and with that person's rights."""

from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import refuse_without
from app.domain import schemas as s
from app.domain.models import Partner, Quote, Shipment, User
from app.services import partners, quotes, shipments


@dataclass(frozen=True)
class Action:
    permission: str
    about: str  # quote | shipment
    description: str


ACTIONS = {
    "ask_vendors": Action("quotes", "quote", "Ask vendors for a rate. Give their names, or none to take the best fits"),
    "remind_vendors": Action("quotes", "quote", "Remind the vendors who were asked and have not answered"),
    "ask_missing_details": Action("quotes", "quote", "Write to the customer for the details still missing"),
    "request_documents": Action("shipments", "shipment", "Write to the customer for the documents still missing"),
    "send_status_update": Action("shipments", "shipment", "Write to the customer where the shipment is"),
}


def _waiting(quote: Quote) -> list:
    return [r for r in quote.rate_requests if r.status in ("sent", "viewed")]


def _named(db: Session, quote: Quote, names: list[str]) -> list[Partner]:
    """Only a vendor that can be pinned down counts. A wrong guess here would be an email to a stranger."""
    asked = quotes.asked_partners(db, quote)
    if not names:
        fits = [x for points, x in partners.rank(db, quote, asked) if points >= 45 and not x.blocked_reason]
        ids = [x.partner.id for x in fits if not x.already_asked][:3]
        return [db.get(Partner, i) for i in ids]
    result = []
    for name in names[:10]:
        found = db.scalars(
            select(Partner)
            .where(shipments.contains(Partner.company, str(name).strip()), Partner.active.is_(True))
            .limit(3)
        ).all()
        exact = [p for p in found if p.company.lower() == str(name).strip().lower()]
        found = exact or found
        if len(found) != 1:
            raise HTTPException(400, f"{name}: {'several vendors match' if found else 'no such vendor'}")
        if found[0].id not in asked:
            result.append(found[0])
    return result


def propose(db: Session, kind: str, reference: str, vendors: list[str]) -> s.AskAction:
    """Checks that it makes sense now, so no button is shown that can only fail."""
    action = ACTIONS.get(kind)
    if action is None:
        raise HTTPException(400, "There is no such action")
    ref = str(reference).strip().upper()
    if action.about == "quote":
        id_ = db.scalar(select(Quote.id).where(Quote.ref == ref))
        if id_ is None:
            raise HTTPException(404, "There is no quote with that reference")
        quote = quotes.get(db, id_)
        if quote.stage not in ("new", "sourcing"):
            raise HTTPException(409, f"{ref} is already marked as {quote.stage}")
        if kind == "ask_vendors":
            chosen = _named(db, quote, vendors)
            if not chosen:
                raise HTTPException(409, "There is no fitting vendor who was not asked yet")
            names = ", ".join(p.company for p in chosen)
            return s.AskAction(
                kind=kind, target_id=id_, partner_ids=[p.id for p in chosen], label=f"Ask {names} about {ref}"
            )
        if kind == "remind_vendors":
            waiting = _waiting(quote)
            if not waiting:
                raise HTTPException(409, "Nobody has a request open that they have not answered")
            return s.AskAction(
                kind=kind, target_id=id_, label=f"Remind {', '.join(r.partner.company for r in waiting)}"
            )
        if not quotes.missing_fields(quote):
            raise HTTPException(409, "Nothing is missing")
        return s.AskAction(kind=kind, target_id=id_, label=f"Write to the customer for what is missing on {ref}")
    row = db.scalar(select(Shipment).where(Shipment.ref == ref))
    if row is None:
        raise HTTPException(404, "There is no shipment with that reference")
    if kind == "request_documents" and not shipments.documents_from_customer(row):
        raise HTTPException(409, "No document is missing from the customer")
    text = (
        "Ask the customer for the missing documents" if kind == "request_documents" else "Send the customer an update"
    )
    return s.AskAction(kind=kind, target_id=row.id, label=f"{text}: {ref}")


def carry_out(db: Session, body: s.AskAction, user: User) -> s.ActionDone:
    action = ACTIONS[body.kind]
    refuse_without(user, action.permission)
    if action.about == "quote":
        quote = quotes.get(db, body.target_id)
        href = f"/quotes/{quote.id}"
        if body.kind == "ask_vendors":
            asked = quotes.request_rates(db, quote, body.partner_ids, user=user)
            text = f"Asking {len(asked)} vendor{'' if len(asked) == 1 else 's'}" if asked else "They were asked already"
            return s.ActionDone(text=text, href=href)
        if body.kind == "remind_vendors":
            waiting = _waiting(quote)
            for request in waiting:
                quotes.remind(db, request, user)
            return s.ActionDone(text=f"Reminding {len(waiting)} vendor{'' if len(waiting) == 1 else 's'}", href=href)
        item: Any = quotes.ask_missing(db, quote, user)
    else:
        about = "document_request" if body.kind == "request_documents" else "status_update"
        item = shipments.draft_to_customer(db, shipments.get(db, body.target_id), about, user)
    db.flush()
    return s.ActionDone(text="The email is written. Read it and approve it to send.", href=f"/approvals?id={item.id}")
