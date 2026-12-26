"""Who may change what. Everyone in a workspace can look at everything in it; roles limit changes."""

from collections.abc import Collection
from dataclasses import dataclass

PERMISSIONS = {
    "manage": "Company settings, mailbox, agents and the team",
    "mail": "Answer mail and approve what the agents wrote",
    "quotes": "Ask vendors for rates, set prices and send quotes",
    "contacts": "Add and change vendors and customers",
    "shipments": "Update shipments and check documents",
    "invoices": "Approve and pay vendor bills, and invoice customers",
}


@dataclass(frozen=True)
class Role:
    label: str
    description: str
    can: frozenset[str]


ROLES: dict[str, Role] = {
    "owner": Role("Owner", "Everything, including other owners", frozenset(PERMISSIONS)),
    "admin": Role("Admin", "Everything except changing owners", frozenset(PERMISSIONS)),
    "operator": Role(
        "All-rounder",
        "All daily work, but no settings",
        frozenset({"mail", "quotes", "contacts", "shipments", "invoices"}),
    ),
    "sales": Role("Sales", "Mail, quotes, vendors and customers", frozenset({"mail", "quotes", "contacts"})),
    "operations": Role(
        "Operations", "Mail, shipments, documents and vendors", frozenset({"mail", "shipments", "contacts"})
    ),
    "accounts": Role(
        "Accounts", "Vendor bills, invoices to customers, and the mail about them", frozenset({"mail", "invoices"})
    ),
    "viewer": Role("View only", "Sees everything, changes nothing", frozenset()),
}

# An email about money or prices needs the right for that, not only for mail.
MAIL_KIND_NEEDS = {
    "quote": "quotes",
    "rate_request": "quotes",
    "rate_reminder": "quotes",
    "quote_followup": "quotes",
    "outcome_notice": "quotes",
    "invoice_dispute": "invoices",
    "customer_invoice": "invoices",
    "payment_reminder": "invoices",
    "vendor_request": "shipments",
    "replacement_request": "shipments",
}


def mail_out_of_reach(can: Collection[str]) -> list[str]:
    """Kinds of outgoing mail that someone with these permissions may read but not decide on."""
    return [kind for kind, needed in MAIL_KIND_NEEDS.items() if needed not in can]


def permissions(role: str) -> frozenset[str]:
    return ROLES[role].can if role in ROLES else frozenset()
