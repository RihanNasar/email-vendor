"""What we sell. Change prices and limits here and nowhere else: the website, the app and Stripe all follow.

managed   set up by whoever runs the platform, paid some other way. No limits.
trial     everything, for TRIAL_DAYS. No card.
starter, team, fleet   Desk, Autopilot and Fleet: paid by card, by the month or the year.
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
    # Slack and WhatsApp alerts are in every plan.
    "integrations": "Integrations with shipping lines and other systems",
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
        Plan("trial", "Free trial", f"Everything, for {TRIAL_DAYS} days", 0, 0, None, 5, ALL),
        Plan(
            "starter",
            "Desk",
            "For a desk that lives in its inbox",
            79,
            790,
            None,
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
                "Alerts in Slack and WhatsApp",
            ),
        ),
        Plan(
            "team",
            "Autopilot",
            "For a desk that wants the routine to run itself",
            199,
            1990,
            None,
            60,
            ALL,
            (
                "Everything in Desk",
                "All integrations: shipping lines, CargoWise, SAP and the API",
                "Agents may send routine mail on their own, if you let them",
                "Import rate sheets, scans too, and quote straight from them",
                "Bills checked against your contracts, down to the cell",
                "Four times the AI reading of Desk",
            ),
        ),
        Plan(
            "fleet",
            "Fleet",
            "For several branches or companies",
            399,
            3990,
            None,
            120,
            ALL,
            (
                "Everything in Autopilot",
                "Several branches or companies, each kept apart",
                "One login to switch between them. We set them up with you",
                "Twice the AI reading of Autopilot",
            ),
        ),
    )
}
FOR_SALE = ("starter", "team", "fleet")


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
