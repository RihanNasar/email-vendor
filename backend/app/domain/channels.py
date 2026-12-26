"""Email and WhatsApp side by side.

Everything here knows people by an address. Someone on WhatsApp gets one too: 971501234567@whatsapp.invalid. So finding
the customer, approving, undoing and the agents work the same for both, and only mail/sender.py has to know which way a
message goes. The ending "invalid" can never exist (RFC 2606), so nothing meant for WhatsApp can ever leave as an email.
"""

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Optional

from fastapi import HTTPException

if TYPE_CHECKING:
    from app.domain.models import Partner

WHATSAPP = "whatsapp.invalid"
_ADDRESS = re.compile(r"(\d{7,15})@whatsapp\.invalid", re.IGNORECASE)


def digits(phone: Optional[str]) -> Optional[str]:
    """ "+971 (0)50 123 4567" -> "971501234567". Only means something when the country code is in it."""
    plain = re.sub(r"\D", "", re.sub(r"\(0\)", "", phone or ""))
    plain = plain[2:] if plain.startswith("00") else plain
    return plain if 7 <= len(plain) <= 15 and not plain.startswith("0") else None


def whatsapp_address(number: str) -> str:
    return f"{number}@{WHATSAPP}"


def number_in(address: Optional[str]) -> Optional[str]:
    """The phone number when this is somebody on WhatsApp, None for an email address."""
    match = _ADDRESS.fullmatch((address or "").strip())
    return match.group(1) if match else None


def shown(address: str) -> str:
    """For sentences people read."""
    number = number_in(address)
    return f"+{number} on WhatsApp" if number else address


def of(address: Optional[str]) -> str:
    return "whatsapp" if number_in(address) else "email"


def address_of(partner: "Partner") -> str:
    """Where this vendor wants to be written to."""
    number = digits(partner.phone) if partner.write_to == "whatsapp" else None
    return whatsapp_address(number) if number else partner.email


def check(to: Iterable[str], cc: Iterable[str] = (), bcc: Iterable[str] = ()) -> None:
    everyone = [*to, *cc, *bcc]
    if len(everyone) > 1 and any(number_in(a) for a in everyone):
        raise HTTPException(
            400, "A WhatsApp message goes to one number at a time. Send the others a message of their own."
        )
