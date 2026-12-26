"""Reference numbers (Q-1001, S-1001) and links."""

from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.domain.models import Counter, CustomerInvoice, Partner, Quote, RateRequest, Shipment


def next_ref(db: Session, prefix: str) -> str:
    """The row lock taken by UPDATE keeps two requests from getting the same number."""
    if db.get(Counter, (tenancy.required(db), prefix)) is None:
        try:
            with db.begin_nested():
                db.add(Counter(name=prefix, value=1000))
        except IntegrityError:
            pass
    value = db.execute(
        update(Counter)
        .where(Counter.name == prefix)
        .values(value=Counter.value + 1)
        .returning(Counter.value)
        .execution_options(synchronize_session=False)
    ).scalar_one()
    return f"{prefix}-{value}"


def _url(path: str) -> str:
    return f"{settings.public_app_url.rstrip('/')}{path}"


def rate_request_url(r: RateRequest) -> str:
    return _url(f"/p/rate/{r.token}")


def hub_url(p: Partner) -> str:
    return _url(f"/p/hub/{p.portal_token}")


def customer_quote_url(q: Quote) -> str:
    return _url(f"/p/quote/{q.public_token}")


def customer_invoice_url(i: CustomerInvoice) -> str:
    return _url(f"/p/invoice/{i.public_token}")


def tracking_url(s: Shipment) -> str:
    return _url(f"/p/track/{s.public_token}")
