"""What each agent is, and how far it may go.

off   the agent does nothing
ask   it writes the email and waits in Approvals
auto  the email leaves by itself after the undo window

An agent can only be given the modes listed here. Prices and money disputes never leave
without a person, whatever anyone sets.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentSpec:
    key: str
    name: str
    description: str
    default_mode: str
    allowed_modes: tuple[str, ...] = ("off", "ask", "auto")
    options: dict[str, float] = field(default_factory=dict)
    option_labels: dict[str, str] = field(default_factory=dict)


AGENTS: dict[str, AgentSpec] = {
    a.key: a
    for a in [
        AgentSpec(
            "triage",
            "Triage",
            "Reads every new email, sorts it, writes a one-line summary and pulls out the shipment details. "
            "It never sends anything.",
            "auto",
            ("off", "auto"),
        ),
        AgentSpec(
            "intake",
            "Intake",
            "When a request is missing something you need to price it, asks the customer for exactly that.",
            "ask",
        ),
        AgentSpec(
            "rate_finder",
            "Rate finder",
            "Reads rate sheets that vendors send, and prices new requests from the ones you have approved. "
            "It never sends anything.",
            "auto",
            ("off", "auto"),
        ),
        AgentSpec(
            "rate_buyer",
            "Rate buyer",
            "When a request is complete, picks the vendors that fit the lane and writes each of them a rate request. "
            "You see why it chose them.",
            "ask",
            ("off", "ask"),
            options={"max_vendors": 4},
            option_labels={"max_vendors": "Vendors to ask per request"},
        ),
        AgentSpec(
            "price_builder",
            "Price builder",
            "When the offers are in, compares them, adds your usual markup and writes the quote for the customer. "
            "It starts again if a better offer comes in before you send it.",
            "ask",
            ("off", "ask"),
            options={"enough_offers": 3},
            option_labels={"enough_offers": "Offers to wait for, unless everyone has answered"},
        ),
        AgentSpec(
            "rate_chaser",
            "Rate chaser",
            "Reminds vendors who have not answered a rate request. Stops as soon as they reply.",
            "ask",
            options={"after_hours": 6, "max_reminders": 2},
            option_labels={
                "after_hours": "Hours of silence before a reminder",
                "max_reminders": "Reminders per vendor",
            },
        ),
        AgentSpec(
            "status_responder",
            "Status responder",
            'Answers "where is my shipment?" using the milestones on file and the tracking link.',
            "ask",
        ),
        AgentSpec(
            "document_chaser",
            "Document chaser",
            "Asks for documents that are still missing when arrival is close.",
            "ask",
            options={"days_before_eta": 5, "repeat_days": 2},
            option_labels={"days_before_eta": "Days before arrival to start", "repeat_days": "Days between reminders"},
        ),
        AgentSpec(
            "customer_updates",
            "Customer updates",
            "Writes to the customer when their cargo leaves, arrives or is delayed, before they have to ask.",
            "ask",
            options={"delay_days": 2},
            option_labels={"delay_days": "Days of delay worth telling them about"},
        ),
        AgentSpec(
            "cutoff_watch",
            "Cut-off watch",
            "Reads the carrier's cut-offs from booking emails, and asks the customer for shipping instructions and "
            "the verified weight before they pass.",
            "ask",
            options={"days_before": 3},
            option_labels={"days_before": "Days before the cut-off to ask"},
        ),
        AgentSpec(
            "quote_followup",
            "Quote follow-up",
            "Checks in with customers who have not answered a quote.",
            "ask",
            options={"after_days": 2, "max_followups": 2},
            option_labels={"after_days": "Days without an answer", "max_followups": "Follow-ups per quote"},
        ),
        AgentSpec(
            "free_time_watch",
            "Free-time watch",
            "Warns you before demurrage starts and keeps count of what it costs once it has.",
            "auto",
            ("off", "auto"),
            options={"warn_days": 3},
            option_labels={"warn_days": "Days before the last free day to warn"},
        ),
        AgentSpec(
            "invoice_auditor",
            "Invoice auditor",
            "Compares each vendor invoice with the rate they quoted and drafts a query when they differ.",
            "ask",
            ("off", "ask"),
        ),
        AgentSpec(
            "biller",
            "Billing",
            "When a job is delivered, prepares the customer's invoice from the price they accepted, and points out what "
            "vendors charged on top. A person checks and sends it.",
            "auto",
            ("off", "auto"),
        ),
        AgentSpec(
            "payment_chaser",
            "Payment chaser",
            "Writes a friendly reminder when a customer's invoice is late. Always asks you first, because you may know that "
            "they have paid.",
            "ask",
            ("off", "ask"),
            options={"after_days": 3, "repeat_days": 7, "max_reminders": 3},
            option_labels={
                "after_days": "Days late before the first reminder",
                "repeat_days": "Days between reminders",
                "max_reminders": "Reminders per invoice",
            },
        ),
        AgentSpec(
            "carrier_tracking",
            "Carrier tracking",
            "Asks the shipping lines you connected in Settings where each shipment is. Ticks off departure and arrival, "
            "moves the dates when they do, and warns you when cargo stays behind or is held. It never sends anything.",
            "auto",
            ("off", "auto"),
            options={"every_hours": 4, "late_days": 1},
            option_labels={
                "every_hours": "Hours between checks",
                "late_days": "Days after the planned departure before it warns you",
            },
        ),
        AgentSpec(
            "disruption_watch",
            "Disruption watch",
            "Notices when a vendor writes about trouble, such as a sick driver, a closed road or a missed ship, or when a "
            "customer wants to add cargo. Marks the shipment, with their own words. It never sends anything.",
            "auto",
            ("off", "auto"),
        ),
        AgentSpec(
            "vendor_chaser",
            "Vendor chaser",
            "Asks the vendor who has the job when a step is late, or when their B/L or proof of delivery is still missing.",
            "ask",
            options={"after_days": 1, "repeat_days": 2, "max_requests": 3},
            option_labels={
                "after_days": "Days late before asking",
                "repeat_days": "Days between reminders",
                "max_requests": "Reminders per shipment",
            },
        ),
    ]
}

# These always wait for a person, even if the agent is on auto.
ALWAYS_ASK_KINDS = {
    *("quote", "invoice_dispute", "rate_request", "replacement_request"),
    *("customer_invoice", "payment_reminder"),
}
