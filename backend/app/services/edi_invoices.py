"""Vendor bills that come as EDI, by mail, by hand or through the connection with another system."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai import documents, edi
from app.domain.events import Actor
from app.domain.models import File, Invoice, Partner
from app.services import files, invoices, shipments


def read(db: Session, partner: Partner, file: File) -> edi.Interchange:
    """Empty, with a reason, when it is not a freight invoice."""
    data = files.load(db, file) or b""
    found = edi.read(documents._plain_text(data), currency=partner.currency)
    return found or edi.Interchange("", problems=["This is not an EDI file (X12 or EDIFACT)."])


def add_all(db: Session, partner: Partner, file: File, *, source: str, actor: Actor) -> tuple[list[Invoice], list[str]]:
    """(the invoices, what was left out and why). Reading the same file again adds nothing."""
    documents.analyse(db, file)
    found, added = read(db, partner, file), []
    problems = list(found.problems)
    for reading in found.invoices:
        same = select(Invoice).where(
            Invoice.partner_id == partner.id,
            func.lower(Invoice.number) == reading.number.lower(),
            Invoice.total == reading.total,
            Invoice.currency == reading.currency,
        )
        if db.scalar(same.limit(1)):
            problems.append(f"{reading.number} is already on file, so it was not added twice.")
            continue
        added.append(
            invoices.create(
                db,
                partner=partner,
                number=reading.number,
                currency=reading.currency,
                lines=reading.lines,
                shipment=shipments.find_by_reference(db, reading.reference),
                file=file,
                issued_on=reading.issued_on,
                due_on=reading.due_on,
                source=source,
                actor=actor,
            )
        )
    # One file, many jobs: it belongs to none of them in particular.
    if len({i.shipment_id for i in added}) > 1:
        file.shipment_id = None
    return added, problems
