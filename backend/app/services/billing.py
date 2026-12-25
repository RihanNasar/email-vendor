"""Paying by card, through Stripe. Card numbers are typed on Stripe's page and never reach us.

Stripe is the only source of truth: whatever happens, we ask it how the subscription stands and copy that. So it does
not matter in what order its messages arrive, or whether one is missing or repeated.
"""

import hashlib
import hmac
import json
import logging
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Optional

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings
from app.core.db import utcnow
from app.domain import plans
from app.domain import schemas as s
from app.domain.events import SYSTEM, record
from app.domain.models import Membership, User, Workspace

log = logging.getLogger(__name__)
API = "https://api.stripe.com/v1"
VERSION = "2024-06-20"  # their answers keep this shape whatever they release
SIGNATURE_SECONDS = 300
LIVE = (*plans.PAYING, "unpaid", "paused")


def enabled() -> bool:
    return bool(settings.stripe_secret_key)


# --- Talking to Stripe ----------------------------------------------------------------------------


def _flat(data: Any, prefix: str = "") -> list[tuple[str, str]]:
    """{"a": {"b": [1]}} -> a[b][0]=1, the way Stripe wants its forms."""
    if isinstance(data, dict):
        return [x for k, v in data.items() for x in _flat(v, f"{prefix}[{k}]" if prefix else k)]
    if isinstance(data, list):
        return [x for i, v in enumerate(data) for x in _flat(v, f"{prefix}[{i}]")]
    if data is None:
        return []
    return [(prefix, str(data).lower() if isinstance(data, bool) else str(data))]


def stripe(method: str, path: str, data: Optional[dict] = None, *, once: Optional[str] = None) -> dict[str, Any]:
    """once: repeating the same call with the same key has no second effect."""
    if not enabled():
        raise HTTPException(503, "Card payment is not set up yet. Write to us and we will arrange it.")
    headers = {"Stripe-Version": VERSION} | ({"Idempotency-Key": once} if once else {})
    pairs = httpx.QueryParams(_flat(data or {}))
    body = {"params": pairs} if method == "GET" else {"content": str(pairs).encode()}
    if method != "GET":
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    try:
        answer = httpx.request(
            method, f"{API}{path}", headers=headers, auth=(settings.stripe_secret_key, ""), timeout=20, **body
        )
        result = answer.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, "The payment service did not answer. Please try again in a moment.") from None
    if answer.status_code >= 400:
        error = result.get("error") or {}
        log.error("Stripe refused %s %s: %s %s", method, path, error.get("type"), error.get("code"))
        if error.get("type") == "card_error":
            raise HTTPException(402, error.get("message") or "The card was refused.")
        raise HTTPException(502, "The payment service refused that. Please try again, or write to us.")
    return result


def _price(plan: plans.Plan, interval: str) -> str:
    """The price in Stripe for a plan. Made on first use, and made anew when it changes here; old subscribers keep theirs."""
    cents = (plan.month if interval == "month" else plan.year) * 100
    key = f"purser_{plan.key}_{interval}"
    found = stripe("GET", "/prices", {"lookup_keys": [key], "active": True, "limit": 1})["data"]
    if found and found[0]["unit_amount"] == cents and found[0]["currency"] == plans.CURRENCY.lower():
        return found[0]["id"]
    new = {
        "currency": plans.CURRENCY.lower(),
        "unit_amount": cents,
        "recurring": {"interval": interval},
        "lookup_key": key,
        "transfer_lookup_key": True,
        "product_data": {"name": f"{settings.app_name} {plan.name}"},
        "metadata": {"plan": plan.key, "interval": interval},
    }
    return stripe("POST", "/prices", new)["id"]


# --- What they do -------------------------------------------------------------------------------------


def _here(db: Session) -> Workspace:
    # Locked, so two people pressing the button at once cannot end up paying twice.
    return db.scalar(select(Workspace).where(Workspace.id == tenancy.required(db)).with_for_update())


def _not_managed(workspace: Workspace) -> None:
    if workspace.plan == "managed":
        raise HTTPException(409, "Your plan is arranged with us directly. Write to us to change it.")


def _page(path: str) -> str:
    return f"{settings.public_app_url.rstrip('/')}{path}"


def _check_people(db: Session, workspace: Workspace, plan: plans.Plan) -> None:
    now = people(db, workspace.id)
    if plan.people is not None and now > plan.people:
        raise HTTPException(
            409,
            f"{plan.name} is for up to {plan.people} people and you have {now}. "
            "Make some of them view only, or switch them off, and try again.",
        )


def choose(db: Session, user: User, plan_key: str, interval: str) -> Optional[str]:
    """The address of the payment page, or None when the plan they already pay for was changed."""
    workspace, plan = _here(db), plans.PLANS[plan_key]
    _not_managed(workspace)
    _check_people(db, workspace, plan)
    if not workspace.stripe_customer_id:
        who = {"name": workspace.name, "email": user.login if "@" in user.login else None}
        made = stripe(
            "POST",
            "/customers",
            {**who, "metadata": {"workspace_id": workspace.id}},
            once=f"fp-customer-{workspace.id}-{int(workspace.created_at.timestamp())}",
        )
        workspace.stripe_customer_id = made["id"]
        db.commit()
        workspace = _here(db)
    current = refresh(db, workspace)
    if current and current["status"] in LIVE:
        item = current["items"]["data"][0]
        change = {
            "items": [{"id": item["id"], "price": _price(plan, interval)}],
            "proration_behavior": "create_prorations",
            "cancel_at_period_end": False,
            "metadata": {"workspace_id": workspace.id, "plan": plan.key},
        }
        stripe("POST", f"/subscriptions/{current['id']}", change)
        refresh(db, workspace)
        record(db, "workspace", 0, "plan", f"{user.name} changed the plan to {plan.name}, by the {interval}", SYSTEM)
        return None
    details: dict[str, Any] = {"metadata": {"workspace_id": workspace.id, "plan": plan.key}}
    left = workspace.trial_ends_at if workspace.plan == "trial" else None
    if left and left > utcnow() + timedelta(hours=49):  # Stripe wants at least 48
        details["trial_end"] = int(left.replace(tzinfo=UTC).timestamp())
    session = stripe(
        "POST",
        "/checkout/sessions",
        {
            "mode": "subscription",
            "customer": workspace.stripe_customer_id,
            "client_reference_id": workspace.id,
            "line_items": [{"price": _price(plan, interval), "quantity": 1}],
            "subscription_data": details,
            "allow_promotion_codes": True,
            "success_url": _page("/settings/billing?paid=1"),
            "cancel_url": _page("/settings/billing"),
        },
    )
    return session["url"]


def cancel(db: Session, user: User, stop: bool) -> None:
    """At the end of what is paid for. Taking it back is as easy."""
    workspace = _here(db)
    _not_managed(workspace)
    if not workspace.stripe_subscription_id:
        raise HTTPException(409, "There is no subscription to change")
    stripe("POST", f"/subscriptions/{workspace.stripe_subscription_id}", {"cancel_at_period_end": stop})
    refresh(db, workspace)
    text = "cancelled the subscription, from the end of the paid period" if stop else "kept the subscription after all"
    record(db, "workspace", 0, "plan", f"{user.name} {text}", SYSTEM)


def portal(db: Session) -> str:
    """Stripe's own page for cards and invoices."""
    workspace = db.get(Workspace, tenancy.required(db))
    if not workspace.stripe_customer_id:
        raise HTTPException(409, "There are no invoices yet")
    data = {"customer": workspace.stripe_customer_id, "return_url": _page("/settings/billing")}
    return stripe("POST", "/billing_portal/sessions", data)["url"]


# --- Copying how it stands ------------------------------------------------------------------------------


def refresh(db: Session, workspace: Workspace) -> Optional[dict[str, Any]]:
    """Ask Stripe, and write down what it says."""
    if not workspace.stripe_customer_id:
        return None
    query = {"customer": workspace.stripe_customer_id, "status": "all", "limit": 20}
    found = [x for x in stripe("GET", "/subscriptions", query)["data"] if x["status"] != "incomplete"]
    if not found:
        return None
    best = max(found, key=lambda x: (x["status"] in plans.PAYING, x["status"] in LIVE, x["created"]))
    price = best["items"]["data"][0]["price"]
    plan = (price.get("metadata") or {}).get("plan") or (best.get("metadata") or {}).get("plan")
    if plan not in plans.FOR_SALE:
        log.error("Subscription %s is for a plan we do not know", best["id"])
        return best
    if best["status"] not in LIVE and workspace.plan == "trial":
        return best  # an attempt that came to nothing does not end their trial
    end = best.get("current_period_end") or best["items"]["data"][0].get("current_period_end")
    workspace.plan, workspace.subscription_status = plan, best["status"]
    workspace.stripe_subscription_id = best["id"]
    workspace.billing_interval = price["recurring"]["interval"]
    workspace.cancel_at_period_end = bool(best.get("cancel_at_period_end"))
    workspace.paid_until = datetime.fromtimestamp(end, UTC).replace(tzinfo=None) if end else None
    db.flush()
    return best


def check_signature(payload: bytes, header: str) -> None:
    secret = settings.stripe_webhook_secret
    if not secret:
        raise HTTPException(503, "Not set up")
    parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
    sent = next((v for k, v in parts if k.strip() == "t"), "")
    if not sent.isdigit() or abs(time.time() - int(sent)) > SIGNATURE_SECONDS:
        raise HTTPException(400, "Bad signature")
    expected = hmac.new(secret.encode(), f"{sent}.".encode() + payload, hashlib.sha256).hexdigest()
    given = [v.strip() for k, v in parts if k.strip() == "v1"]
    if not any(hmac.compare_digest(expected.encode(), v.encode()) for v in given):
        raise HTTPException(400, "Bad signature")


def heard(db: Session, payload: bytes) -> None:
    """A message from Stripe says who it is about. The rest we ask for."""
    try:
        thing = json.loads(payload)["data"]["object"]
        customer = thing["customer"] if thing.get("object") != "customer" else thing["id"]
    except (ValueError, KeyError, TypeError):
        return
    workspace = db.scalar(select(Workspace).where(Workspace.stripe_customer_id == customer)) if customer else None
    if workspace is None or workspace.plan == "managed":
        return
    tenancy.use(db, workspace.id)
    refresh(db, workspace)
    db.commit()


# --- Limits -----------------------------------------------------------------------------------------------


def people(db: Session, workspace_id: int) -> int:
    """Everyone who can change something. Looking is free."""
    return (
        db.scalar(
            select(func.count(Membership.id))
            .join(Membership.user)
            .where(
                Membership.workspace_id == workspace_id,
                Membership.active.is_(True),
                Membership.role != "viewer",
                User.active.is_(True),
            )
        )
        or 0
    )


def room_for_one_more(db: Session) -> None:
    workspace = db.scalar(select(Workspace).where(Workspace.id == tenancy.required(db)).with_for_update())
    plan = plans.of(workspace)
    if plan.people is not None and people(db, workspace.id) >= plan.people:
        raise HTTPException(
            402,
            f"{plan.name} is for up to {plan.people} people. Choose a larger plan, or add them as view only for free.",
        )


def includes(db: Session, feature: str) -> bool:
    return plans.has(db.get(Workspace, tenancy.required(db)), feature)


def need(db: Session, feature: str) -> None:
    if not includes(db, feature):
        name = plans.cheapest_with(feature).name
        raise HTTPException(
            402, f"{plans.FEATURES[feature]} are part of the {name} plan. You can change plans in Settings."
        )


# --- API shapes ---------------------------------------------------------------------------------------------


def offer() -> list[s.PlanOut]:
    return [
        s.PlanOut(
            key=p.key,
            name=p.name,
            about=p.about,
            month=p.month,
            year=p.year,
            people=p.people,
            points=list(p.points),
        )
        for p in (plans.PLANS[k] for k in plans.FOR_SALE)
    ]


def standing(workspace: Workspace) -> s.PlanStanding:
    plan = plans.of(workspace)
    left = None
    if workspace.plan == "trial" and workspace.trial_ends_at:
        left = max(0, -(-int((workspace.trial_ends_at - utcnow()).total_seconds()) // 86400))
    return s.PlanStanding(
        key=plan.key,
        name=plan.name,
        ended=plans.ended(workspace),
        trial_days_left=left,
        payment_failed=workspace.subscription_status in ("past_due", "unpaid"),
        features=sorted(plan.features),
    )


def to_out(db: Session) -> s.BillingOut:
    workspace = db.get(Workspace, tenancy.required(db))
    return s.BillingOut(
        **standing(workspace).model_dump(),
        interval=workspace.billing_interval,
        status=workspace.subscription_status,
        trial_ends_at=workspace.trial_ends_at,
        paid_until=workspace.paid_until,
        cancelled=workspace.cancel_at_period_end,
        has_invoices=bool(workspace.stripe_customer_id),
        people=people(db, workspace.id),
        people_limit=plans.of(workspace).people,
        card_payment=enabled(),
        contact_email=settings.sales_email or None,
        currency=plans.CURRENCY,
        plans=offer(),
    )
