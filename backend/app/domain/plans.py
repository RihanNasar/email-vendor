"""What we sell. Change prices and limits here and nowhere else: the website, the app and Stripe all follow.

managed   set up by whoever runs the platform, paid some other way. No limits.
trial     everything, for TRIAL_DAYS. No card.
starter, team   paid by card, by the month or the year.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from app.core.db import utcnow
from app.domain.models import Workspace

TRIAL_DAYS = 14
CURRENCY = "USD"
# While a card is being retried nobody is locked out.
PAYING = ("active", "trialing", "past_due")

FEATURES = {
    "contract_rates": "Contract rate sheets",
    "auto_send": "Agents that send on their own",
}


@dataclass(frozen=True)
class Plan:
    key: str
    name: str
    about: str
    month: Optional[int]  # whole dollars; None: not for sale
    year: Optional[int]
    people: Optional[int]  # who can change things. View-only colleagues are free. None: any number
    ai_budget_usd: Optional[float]
    features: frozenset[str]
    points: tuple[str, ...] = ()


ALL = frozenset(FEATURES)
PLANS = {
    p.key: p
    for p in (
        Plan("managed", "Managed", "Set up by us", None, None, None, None, ALL),
        Plan("trial", "Free trial", f"Everything, for {TRIAL_DAYS} days", 0, 0, 10, 5, ALL),
        Plan(
            "starter",
            "Starter",
            "For a small desk that lives in its inbox",
            149,
            1490,
            3,
            15,
            frozenset(),
            (
                "Email and WhatsApp in one inbox, sorted, with reply deadlines",
                "Quotes from any message, vendor offers side by side",
                "Your Excel job sheet, in and out",
                "Shipments, cut-offs, documents and free time",
                "Vendor bills checked against the price agreed for the job",
                "Invoices to customers, and reminders when they are late",
                "Links for customers and vendors, no login needed",
                "Tracking from shipping lines, alerts in Slack or WhatsApp",
                "CargoWise, SAP and API connections, EDI invoices",
            ),
        ),
        Plan(
            "team",
            "Team",
            "For forwarders with contract rates and several desks",
            349,
            3490,
            10,
            60,
            ALL,
            (
                "Everything in Starter",
                "Import rate sheets, scans too, and quote straight from them",
                "Bills checked against your contracts, down to the cell",
                "Agents may send routine mail on their own, if you let them",
                "Four times the AI reading",
            ),
        ),
    )
}
FOR_SALE = ("starter", "team")


def of(workspace: Workspace) -> Plan:
    return PLANS.get(workspace.plan) or PLANS["managed"]


def ended(workspace: Workspace, now: Optional[datetime] = None) -> bool:
    """Nothing is deleted. They can look and take their data out, but nothing changes and no mail moves."""
    if workspace.plan == "trial":
        return workspace.trial_ends_at is not None and workspace.trial_ends_at <= (now or utcnow())
    if workspace.plan in FOR_SALE:
        return workspace.subscription_status not in PAYING
    return False


def has(workspace: Optional[Workspace], feature: str) -> bool:
    return workspace is None or feature in of(workspace).features


def cheapest_with(feature: str) -> Plan:
    return next(PLANS[k] for k in FOR_SALE if feature in PLANS[k].features)
