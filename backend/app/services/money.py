"""Turning a vendor's charges into ours. The same rules as frontend/src/features/quotes/money.ts."""

from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any


def round2(value: float) -> float:
    return float(Decimal(repr(value)).quantize(Decimal("0.01"), ROUND_HALF_UP))


def sell_lines(cost_lines: Sequence[dict[str, Any]], cost: float, markup_pct: float) -> list[dict[str, Any]]:
    """Each charge at our price. Rounding differences go on the largest line, so they always add up."""
    target = round2(cost * (1 + markup_pct / 100))
    lines = [{"label": x["label"], "amount": x["amount"]} for x in cost_lines] or [{"label": "Total", "amount": cost}]
    original = sum(x["amount"] for x in lines)
    largest = max(lines, key=lambda x: x["amount"])
    if not original:
        largest["amount"] = target
        return lines
    for line in lines:
        line["amount"] = round2(line["amount"] * target / original)
    largest["amount"] = round2(largest["amount"] + target - sum(x["amount"] for x in lines))
    return lines
