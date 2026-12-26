"""Reading freight mail with patterns alone.

Used when there is no AI key or the service is down, to convert units, and to check what a model says.
A pattern that is unsure returns nothing: an empty field gets asked about, a wrong one gets quoted.
"""

import re
from calendar import monthrange
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, NamedTuple, Optional

from app.ai import places
from app.core.db import utcnow
from app.mail.parser import tidy

_I = re.IGNORECASE


class Hit(NamedTuple):
    value: Any
    evidence: str  # exact words in the text
    confidence: float


def squash(text: str) -> str:
    return " ".join(text.split())


# --- Numbers and units ------------------------------------------------------------------

NUMBER = r"\d{1,3}(?:[ \u00a0\u202f']\d{3})+(?:[.,]\d{1,2})?(?!\d)|\d[\d.,]*\d|\d"


def parse_number(text: str, *, thousands_dot: bool = False) -> Optional[float]:
    """ "1,850.00", "1.850,00", "1 850" and "12,5". thousands_dot: read "1.850" as 1850."""
    text = re.sub(r"[\s\u00a0\u202f']", "", text).strip(".,")
    if not re.fullmatch(r"\d[\d.,]*", text):
        return None
    dot, comma = text.rfind("."), text.rfind(",")
    if dot >= 0 and comma >= 0:
        decimal = "." if dot > comma else ","
        text = text.replace("," if decimal == "." else ".", "").replace(",", ".")
    elif comma >= 0:
        if re.fullmatch(r"\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})+,\d{3}", text):  # 1,850 and Indian 1,85,000
            text = text.replace(",", "")
        elif text.count(",") == 1:
            text = text.replace(",", ".")
        else:
            return None
    elif dot >= 0 and (text.count(".") > 1 or (thousands_dot and re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", text))):
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", text):
            return None
        text = text.replace(".", "")
    try:
        return float(text)
    except ValueError:
        return None


_WEIGHT_UNITS = {"kg": 1.0, "t": 1000.0, "lb": 0.45359237, "g": 0.001}
_WEIGHT = re.compile(
    rf"(?<![\w.,])(?P<n>{NUMBER})\s*(?P<k>k)?\s*-?(?P<unit>kgs?|kilos?|kilograms?|m\.?t\.?s?|tons?|tonnes?|metric\s+tonn?e?s?"
    r"|t|lbs?|pounds?)\b\.?(?!\s*(?:truck|trailer|lorry|crane|forklift|capacity|/|per\b))",
    _I,
)
_PIECES = (
    r"(?:pallets?|plts?|skids?|cartons?|ctns?|boxes|box|crates?|cases?|drums?|barrels?|bags?|jumbo bags?|big bags?|sacks?"
    r"|rolls?|bundles?|bales?|coils?|reels?|packages?|pkgs?|pieces?|pcs|units?|ibcs?|cylinders?|vehicles?|cars?)"
)


def _weight_unit(word: str) -> str:
    word = word.lower().replace(".", "")
    if word.startswith("k"):
        return "kg"
    return "lb" if word.startswith(("lb", "pound")) else "t"


def _weights(text: str) -> Iterator[Hit]:
    for m in _WEIGHT.finditer(text):
        unit = _weight_unit(m["unit"])
        value = parse_number(m["n"], thousands_dot=unit == "kg")
        if not value:
            continue
        confidence = 0.85
        if unit == "kg" and re.fullmatch(r"\d+\.\d{3}", m["n"]):
            confidence = 0.5  # 12.500 kg: twelve and a half, or twelve thousand five hundred?
        start, evidence = m.start(), m[0]
        before, after = text[max(0, start - 45) : start], text[m.end() : m.end() + 25]
        kilos = value * _WEIGHT_UNITS[unit]
        if re.match(r"\s*(?:each|per\b|a piece|/)", after, _I) or re.search(
            r"\b(?:each|per \w+)\s*[:=]?\s*$", before, _I
        ):
            count = re.search(rf"(\d{{1,5}})\s*(?:x\s*)?{_PIECES}[^\d\n]{{0,25}}$", before, _I)
            if not count:
                continue
            kilos *= int(count[1])
            evidence, confidence = text[start - len(before) + count.start() : m.end()], 0.65
        elif re.search(r"\b(?:max(?:imum)?|up to|over|net|tare|n\.?w\.?)\W*(?:weight)?\W*$", before, _I):
            confidence -= 0.25
        elif re.search(r"\b(?:gross|total|g\.?w\.?)\b[^.\n]{0,30}$", before, _I):
            confidence = max(confidence, 0.9)
        yield Hit(round(kilos, 3), squash(evidence), confidence)


def parse_weight(text: str) -> Optional[Hit]:
    """In kilograms."""
    return max(_weights(text), key=lambda h: h.confidence, default=None)


_VOLUME = re.compile(
    rf"(?<![\w.,])(?P<n>{NUMBER})\s*(?P<unit>cbm|c\.b\.m\.?|m3|m³|cu\.?\s?m(?:eters?|etres?)?|cubic\s+met(?:er|re)s?"
    r"|cft|cu\.?\s?ft|cubic\s+feet)(?![\w])",
    _I,
)


def parse_volume(text: str) -> Optional[Hit]:
    """In cubic metres."""
    best = None
    for m in _VOLUME.finditer(text):
        value = parse_number(m["n"])
        if not value:
            continue
        if "f" in m["unit"].lower():
            value *= 0.0283168
        total = re.search(r"\btotal\b[^.\n]{0,30}$", text[max(0, m.start() - 40) : m.start()], _I)
        hit = Hit(round(value, 3), squash(m[0]), 0.9 if total else 0.85)
        if best is None or hit.confidence > best.confidence:
            best = hit
    return best


# --- Money ------------------------------------------------------------------------------

_CURRENCIES = (
    "USD EUR GBP AED SAR QAR KWD BHD OMR JOD EGP INR PKR BDT LKR CNY RMB CNH HKD TWD JPY KRW SGD MYR THB VND IDR PHP TRY CHF"
    " SEK NOK DKK PLN CZK RON RUB ZAR KES TZS NGN GHS MAD CAD AUD NZD MXN BRL"
).split()
_SYMBOLS = {
    **{"us$": "USD", "usd$": "USD", "$": "USD", "€": "EUR", "£": "GBP", "₹": "INR", "rs.": "INR", "inr.": "INR"},
    **{"rmb": "CNY", "cnh": "CNY", "¥": "CNY", "dhs": "AED", "dhs.": "AED", "dh": "AED", "sr": "SAR", "s.r.": "SAR"},
    **{"euro": "EUR", "euros": "EUR", "dollars": "USD", "us dollars": "USD", "riyals": "SAR", "dirhams": "AED"},
}
_CODE = rf"(?:US\s?\$|(?:{'|'.join(_CURRENCIES)})(?![A-Za-z])|\$|€|£|₹|¥|(?:Dhs?|S\.?R|Rs)\.?(?=\s*\d))"
_AFTER = rf"(?:(?:{'|'.join(_CURRENCIES)})\b|€|£|\$|(?:US )?dollars|euros?|dhs?\b|riyals|dirhams|SR\b)"
_MONEY = re.compile(
    rf"(?<![A-Za-z0-9])(?P<c1>{_CODE})\s*[:=]?\s*(?P<n1>{NUMBER})(?P<k1>k\b)?|(?<![\w.,$€£])(?P<n2>{NUMBER})(?P<k2>k)?\s*(?P<c2>{_AFTER})",
    _I,
)
_THREE_DECIMALS = {"KWD", "BHD", "OMR", "JOD"}


class Money(NamedTuple):
    currency: str
    amount: float
    start: int
    end: int


def parse_currency(text: str) -> Optional[str]:
    key = squash(text).lower().replace("us $", "us$")
    code = _SYMBOLS.get(key) or (key.upper() if key.upper() in _CURRENCIES else None)
    return {"RMB": "CNY", "CNH": "CNY"}.get(code or "", code)


def find_money(text: str) -> list[Money]:
    found = []
    for m in _MONEY.finditer(text):
        currency = parse_currency(m["c1"] or m["c2"])
        amount = currency and parse_number(m["n1"] or m["n2"], thousands_dot=currency not in _THREE_DECIMALS)
        if amount is not None and currency:
            if m["k1"] or m["k2"]:
                amount *= 1000
            found.append(Money(currency, round(amount, 2), m.start(), m.end()))
    return found


def numbers_in(text: str) -> set[float]:
    """Every number in the text, in each way it can be read. For checking amounts a model reports."""
    found: set[float] = set()
    for m in re.finditer(NUMBER, text):
        for reading in (parse_number(m[0]), parse_number(m[0], thousands_dot=True)):
            if reading is not None:
                found.add(round(reading, 2))
                if text[m.end() : m.end() + 1].lower() == "k":
                    found.add(round(reading * 1000, 2))
    return found


# --- Dates ------------------------------------------------------------------------------

_MONTHS = {
    name: i
    for i, names in enumerate(
        "jan january|feb february|mar march|apr april|may|jun june|jul july|aug august|sep sept september|oct october"
        "|nov november|dec december".split("|"),
        1,
    )
    for name in names.split()
}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
_DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}}-\d{{1,2}}-\d{{1,2}})"
    rf"|(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?[\s\-/.,]*(?:of\s+)?(?P<m1>{_MONTH})\b\.?(?:[\s\-/.,]*(?P<y1>20\d\d|\d\d\b(?!\s*[:%])))?"
    rf"|(?P<m2>{_MONTH})\.?[\s\-]*(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?:[\s,\-]+(?P<y2>20\d\d))?"
    r"|(?P<a>\d{1,2})[/.\-](?P<b>\d{1,2})[/.\-](?P<y3>20\d\d|\d\d)\b"
    r"|(?P<word>today|tomorrow|end of (?:the |this )?month|month[- ]end|end of next month)"
    rf"|(?:(?:next|this|coming|on|by)\s+)?(?P<wd>{'|'.join(_WEEKDAYS)})"
    r"|(?P<nw>next week))\b",
    _I,
)


def _build(y: int, m: int, d: int) -> Optional[date]:
    try:
        return date(y + 2000 if y < 100 else y, m, d)
    except ValueError:
        return None


def _month_end(day: date) -> date:
    return day.replace(day=monthrange(day.year, day.month)[1])


def dates(text: str, today: Optional[date] = None) -> Iterator[tuple[re.Match, date, float]]:
    today = today or utcnow().date()
    for m in _DATE.finditer(text):
        found, sure = None, 0.85
        if m["iso"]:
            found = _build(*map(int, m["iso"].split("-")))
        elif m["d1"] or m["d2"]:
            month, day = _MONTHS[(m["m1"] or m["m2"]).lower()], int(m["d1"] or m["d2"])
            if year := m["y1"] or m["y2"]:
                found = _build(int(year), month, day)
            else:
                found = _build(today.year, month, day)
                if found and found < today - timedelta(days=60):  # "5 January", written in December
                    found = _build(today.year + 1, month, day)
        elif m["y3"]:
            a, b, y = int(m["a"]), int(m["b"]), int(m["y3"])
            found = _build(y, b, a) if b <= 12 else _build(y, a, b)
            if a <= 12 and b <= 12 and a != b:
                sure = 0.55  # 05/06: day first is a guess
        elif m["wd"]:
            ahead = (_WEEKDAYS.index(m["wd"].lower()) - today.weekday()) % 7 or 7
            found, sure = today + timedelta(days=ahead), 0.6
        elif m["nw"]:
            found, sure = today + timedelta(days=7 - today.weekday()), 0.5
        elif m["word"]:
            word = m["word"].lower()
            if word == "end of next month":
                found = _month_end(_month_end(today) + timedelta(days=1))
            else:
                found = {"today": today, "tomorrow": today + timedelta(days=1)}.get(word, _month_end(today))
        if found:
            yield m, found, sure


def parse_date(text: str, today: Optional[date] = None) -> Optional[Hit]:
    for m, day, sure in dates(text, today):
        return Hit(day, squash(m[0]), sure)
    return None


def _date_after(label: re.Pattern, text: str, today: Optional[date], reach: int = 45) -> Optional[Hit]:
    for m in label.finditer(text):
        rest = text[m.end() : m.end() + reach].split("\n\n")[0]
        for d, day, sure in dates(rest, today):
            return Hit(day, squash(text[m.start() : m.end() + d.end()]), sure)
    return None


# --- Shipment details -------------------------------------------------------------------

INCOTERMS = "EXW FCA FAS FOB CFR CIF CPT CIP DAP DPU DAT DDP DDU".split()
_INCOTERM = re.compile(
    r"\b(?:EXW|FCA|FAS|FOB|CFR|CNF|CIF|CPT|CIP|DAP|DPU|DAT|DDP|DDU)\b|\bC&F\b|\bC\+F\b"
    r"|\b(?i:exw|fob|cif|cfr|ddp|dap|ddu|ex[- ]works|fca)\b"
)
_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10}
_BOX = r"(?:hc|hq|high\s?cube|gp|dc|dv|std?|standard|dry|rf|rh|reefers?|ot|open\s?top|fr|flat\s?racks?|tk|tank)"
_CONTAINER = re.compile(
    rf"(?<![\w.,])(?:(?P<n>\d{{1,3}})\s*(?:[x×*]|units?(?: of)?|nos?\.?(?: of)?)?\s*|(?P<w>{'|'.join(_NUMBER_WORDS)})\s+)?"
    rf"(?<!\d)(?P<size>20|40|45)\s*(?P<ft>(?:'|’|′|\"|ft\b\.?|feet\b|foot\b|-?ft\.?|')\s*)?[\s\-]*(?P<type>{_BOX}\b)?"
    rf"(?P<word>\s*(?:[\w ]{{0,12}}\s)?(?:containers?|cntrs?|fcl)\b)?",
    _I,
)
_BOX_NAMES = {"hq": "HC", "hc": "HC", "gp": "GP", "dc": "GP", "dv": "GP", "st": "GP", "std": "GP", "standard": "GP"}
_BOX_NAMES |= {"dry": "GP", "rf": "RF", "rh": "RF", "ot": "OT", "fr": "FR", "tk": "TK", "tank": "TK"}


def _box_type(word: Optional[str]) -> str:
    key = re.sub(r"\s", "", (word or "").lower())
    if key.startswith("highcube"):
        return "HC"
    for start, name in (("reefer", "RF"), ("opentop", "OT"), ("flatrack", "FR")):
        if key.startswith(start):
            return name
    return _BOX_NAMES.get(key, "")


def containers(text: str) -> Optional[Hit]:
    """ "2x40HC", "1 x 20' GP" and "a 40ft container" become "2 x 40HC", "1 x 20GP" and "1 x 40ft"."""
    parts: dict[str, int] = {}
    evidence = []
    for m in _CONTAINER.finditer(text):
        kind = _box_type(m["type"])
        if not (kind or m["ft"] or m["word"]):
            continue
        if not kind and not m["word"] and not m["n"] and not m["w"]:
            continue  # "20 ft" alone is a length
        if not m["n"] and text[: m.start("size")][-1:] in (".", ","):  # the tail of "1,40..."
            continue
        count = int(m["n"]) if m["n"] else _NUMBER_WORDS.get((m["w"] or "one").lower(), 1)
        if not 0 < count <= 200:
            continue
        swapped = re.match(r"\s*[x×*]\s*(\d{1,3})\b(?!\s*(?:cm|mm|m\b))", text[m.end() :]) if not m["n"] else None
        if swapped:
            count = int(swapped[1])
        label = f"{m['size']}{kind or 'ft'}"
        if label not in parts:  # the same box named twice is one request
            parts[label] = count
            evidence.append(squash(m[0] + (swapped[0] if swapped else "")))
    if not parts:
        return None
    return Hit(" + ".join(f"{n} x {label}" for label, n in parts.items()), evidence[0], 0.85)


_HS = re.compile(
    r"\b(?:H\.?S\.?|HTS|tariff)\s*(?:codes?|no\.?|numbers?|headings?)?\s*[:#\-]?\s*((?:\d{4}[.\s]?\d{2}(?:[.\s]?\d{2}){0,2}|\d{4})"
    r"(?![\d]))",
    _I,
)
_PACKAGES = re.compile(rf"(?<![\w.,])(\d[\d,]{{0,8}})\s*(?:x\s*)?(?:euro\s+|wooden\s+|standard\s+)?({_PIECES})\b", _I)
_DIMENSIONS = re.compile(
    r"(?<![\w.])\d{1,5}(?:[.,]\d+)?\s*(?:cm|mm|m|in)?\s*[x×*]\s*\d{1,5}(?:[.,]\d+)?\s*(?:cm|mm|m|in)?\s*[x×*]\s*"
    r"\d{1,5}(?:[.,]\d+)?\s*(?:cms?|mm|mtrs?|meters?|metres?|m|inch(?:es)?|in|\")(?![\w])",
    _I,
)
_MODES = {
    "air": r"\bair[\s-]?(?:freight|cargo|shipment|shipping|waybill)\b|\bby air\b|\bAWB\b|\bvia air\b",
    "rail": r"\brail[\s-]?(?:freight|way)?\b(?! ?ing)",
    "road": r"\b(?:road freight|by (?:road|truck)|trucking|land (?:freight|transport)|FTL|LTL|tautliner|curtain ?sider"
    r"|flatbed|lowbed|13\.6 ?m|trailers?|trucks?)\b",
    "sea": r"\b(?:sea|ocean)[\s-]?(?:freight|shipment|shipping|cargo)?\b(?=\s|$|[.,:;)?])|\bby (?:sea|vessel|ship)\b|\bFCL\b|\bLCL\b"
    r"|\bport of (?:loading|discharge)\b",
}
_SERVICES = [
    (r"\bdoor[\s-]*(?:to|2)[\s-]*door\b|\bD2D\b", "Door to door"),
    (r"\bdoor[\s-]*to[\s-]*port\b", "Door to port"),
    (r"\bport[\s-]*to[\s-]*door\b", "Port to door"),
    (r"\bport[\s-]*to[\s-]*port\b", "Port to port"),
    (r"\bairport[\s-]*to[\s-]*airport\b", "Airport to airport"),
    (r"\bFCL\b", "FCL"),
    (r"\bLCL\b", "LCL"),
    (r"\bFTL\b|\bfull truck ?load\b", "FTL"),
    (r"\bLTL\b|\bpart load\b", "LTL"),
]
_HAZARD = re.compile(
    r"\bdangerous goods\b|\bhazardous\b|\bhazmat\b|\bimo\s+class\s*\d|\bimdg\b|\bUN\s?\d{4}\b|\bclass\s+[1-9](?:\.\d)?\s+(?:dg|cargo)\b"
    r"|(?-i:\bDG\b)",
    _I,
)
_TEMPERATURE = re.compile(
    r"[+\-−]?\d{1,2}\s*°?\s*C?\s*(?:to|/|–|-|and)\s*[+\-−]?\d{1,2}\s*(?:°\s*C?|degrees?(?: celsius)?|deg\s?C)(?!\w)"
    r"|(?<![\d.])[+\-−]?\d{1,2}\s*(?:°\s*C?|degrees?(?: celsius)?|deg\s?C)(?!\w)|(?<![\d.\w])[+\-−]\d{1,2}\s?C\b",
    _I,
)
_READY = re.compile(
    r"\b(?:ready(?:\s+date)?|crd|pick[\s-]?up(?:\s+date)?|available(?:\s+from)?|collection(?:\s+date)?|shipping date"
    r"|ship(?:ment)? date|loading date|etd|dispatch(?:\s+date)?)\b",
    _I,
)
_VALUE = re.compile(r"\b(?:cargo|goods|invoice|declared|commercial|shipment|total)?\s*(?:value[ds]?|worth)\b", _I)

_GENERIC = re.compile(
    r"^(?:(?:the|our|some|a|an|this|these|general|various|following|below|above|mentioned|attached|my|your|all|any)\s+)*"
    r"(?:goods?|cargo|freight|shipments?|items?|products?|materials?|it|them|containers?|stuff|packages?|weight|quote|quotation"
    r"|details|rates?|prices?|each|total|loading|discharge|origin|documents?|days?|weeks?|invoice|payment|service|services)?$",
    _I,
)
_STOP = re.compile(
    r"\s+(?:from|to|for|by|via|with|and\s+(?:need|want|would|are|is|we|please|the)|in\s+\d|on|at|ready|please|weighing"
    r"|which|that|is|are|will|approx\w*|about|total|gross|we|need|per|hs|using|under|worth|value\w*)\b.*|\s*[,;.(\n:|].*|\s+[-–]\s.*"
    r"|\s+\d[\d,.]*\s*(?:kgs?|tons?|cbm|mt|t)\b.*|\s*\?.*",
    _I | re.DOTALL,
)
_COMMODITY_LABEL = re.compile(
    r"^[ \t>*\-•]*(?:commodity|commodities|cargo(?: description| details)?|goods(?: description)?|description(?: of goods)?"
    r"|products?|items?|material)[ \t]*[:=\-–][ \t]*([^\n]{3,160})",
    _I | re.MULTILINE,
)
_COMMODITY_OF = re.compile(
    rf"(?:\b{_PIECES}|\b(?:tons?|tonnes?|kgs?|mt|cbm|containers?|shipments?|loads?|consignments?|cargo)|\d{{2}}\s?(?:hc|hq|gp|dc|ft|'))"
    r"\s+(?:full\s+|loaded\s+)?(?:of|with|containing)\s+([A-Za-z][^\n]{2,80})",
    _I,
)
_COMMODITY_AFTER_UNIT = re.compile(
    rf"\d\s*(?:{_PIECES}|tons?|tonnes?|kgs?|mt)\s+([A-Za-z][A-Za-z \-&/]{{3,60}}?)\s+(?:from|to)\b", _I
)
_COMMODITY_VERB = re.compile(
    r"\b(?:ship|shipping|move|moving|transport|send|import|importing|export|exporting)\s+(?:\d[\w.,x ]*?\s+(?:of\s+)?)?"
    r"([A-Za-z][A-Za-z \-&/]{3,60}?)\s+(?:from|to)\b",
    _I,
)


def _tidy_commodity(text: str) -> Optional[str]:
    text = _STOP.sub("", squash(text)).strip(" -–:*,.")
    if (
        not 3 <= len(text) <= 100
        or _GENERIC.match(text)
        or place(text)
        or re.match(r"(?:kgs?|tons?|lbs?|cbm|each|per)\b", text, _I)
        or re.fullmatch(rf"[\d\s]*{_PIECES}", text, _I)
    ):
        return None
    return text


def commodity(text: str) -> Optional[Hit]:
    for m in _COMMODITY_LABEL.finditer(text):
        value = m[1].strip().rstrip(".;,")
        value = re.split(r"\s{3,}|\s\|\s|;|\.\s", value)[0].strip()
        if not _GENERIC.match(value) and re.search(r"[A-Za-z]{3}", value) and not place(value):
            return Hit(value[:200], value, 0.85)
    for pattern, sure in ((_COMMODITY_OF, 0.75), (_COMMODITY_AFTER_UNIT, 0.65), (_COMMODITY_VERB, 0.6)):
        for m in pattern.finditer(text):
            if value := _tidy_commodity(m[1]):
                return Hit(value[0].upper() + value[1:], value, sure)
    return None


# --- Places and lanes -------------------------------------------------------------------


class Place(NamedTuple):
    city: Optional[str]
    country: Optional[str]
    known: bool


_NOT_A_PLACE = re.compile(
    r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|\btoday\b|\btomorrow\b|\bmorning\b|\bme\b|\byou\b|\byour\b|\bour\b|\bus\b|\bwe\b"
    r"|\bmy\b|\bnow\b|\bbelow\b|\bconfirm\b|\bdoor\b(?!\s*,)|\bbe\b|\bthis\b|\bcustomer\b|\bcompany\b|\bstart\b|\bfinish\b|\bquote\b"
    r"|\barrange\b|\bknow\b|\bget\b|\bsend\b|\bdate\b|\bemail\b|\bweek\b|\bmonth\b|\bavoid\b|\bincrease\b|\bproceed\b",
    _I,
)


def place(text: str) -> Optional[Place]:
    """ "Shanghai, China", "PVG", "Port of Jeddah" or "Foshan". None when it does not read like a place."""
    text = squash(text).strip(" .,;:-–()*'\"")
    text = re.sub(r"\((?:[^()]*)\)\s*$", lambda m: ", " + m[0].strip(" ()"), text) if "(" in text else text
    text = re.sub(
        r"^(?:the\s+)?(?:(?:sea|air|dry\s+)?port|city|airport|warehouse|factory|door|works)\s+(?:of|in|at)\s+",
        "",
        text,
        flags=_I,
    )
    text = (
        re.sub(r"[\s,]+(?:sea\s?port|air\s?port|dry port|port|city|icd|cfs|warehouse|factory)$", "", text, flags=_I)
        or text
    )
    text = text.strip(" ,.-")
    if not text or len(text) > 80:
        return None
    if text.isupper() and text in places.CODES:
        return Place(*places.CODES[text], True)
    key = text.lower()
    if key in places.CITIES:
        return Place(*places.CITIES[key], True)
    if (country := places.country(text)) and (key != "us" or text == "US"):
        return Place(None, country, True)
    parts = [p.strip() for p in re.split(r"[,/]|\s[-–]\s", text) if p.strip()]
    if len(parts) > 1:
        found = [place(p) for p in parts[:5]]
        country = next((p.country for p in reversed(found) if p and p.known), None)
        city = next((p.city for p in found if p and p.known and p.city), None)
        if city:
            return Place(city, next((p.country for p in found if p and p.city == city), country), True)
        if country and re.match(r"[^\W\d]", parts[0]) and len(parts[0]) <= 60:
            return Place(None, country, True) if places.country(parts[0]) else Place(parts[0], country, True)
        return None
    words = text.split()
    for cut in range(len(words) - 1, 0, -1):  # "Shanghai China", "Jeddah KSA", "Foshan China"
        head, tail = " ".join(words[:cut]), " ".join(words[cut:])
        if (
            (country := places.country(tail))
            and tail.lower() != "us"
            and not _NOT_A_PLACE.search(head)
            and len(words) <= 5
        ):
            inner = places.CITIES.get(head.lower())
            return Place(inner[0] if inner else head, country, True)
        if tail.isupper() and tail in places.CODES and head.lower() in places.CITIES:
            return Place(*places.CITIES[head.lower()], True)
    if _NOT_A_PLACE.search(text) or len(words) > 4 or any(c.isdigit() for c in text):
        return None
    if all(w[0].isupper() or w.lower() in ("al", "el", "de", "la", "le", "bin", "of") for w in words):
        return Place(text, None, False)
    return None


_END = (
    r"(?=\s+(?:for|by|via|with|on|in\s|and\b(?!\s+[A-Z][a-z]+,)|ready|please|asap|as\b|we\b|weight|total|gross|is|are|commodity|cargo|incoterm"
    r"|terms|fob|cif|exw|ddp|dap|cfr|fcl|lcl|\d|under|using|at\b|per\b|if\b|door|port to|then|has|have|around|about|approx\w*|next|this|before|after"
    r"|urgent\w*|thanks|thank)\b|\s+[-–|]\s|\s*[.;:!?\n\r|]|\s*,\s*(?=\d|[a-z])|\s*\(|\s*$)"
)
_NAME = r"[^\W\d_][^\n.;:!?|<>@]{1,60}?"
_FROM_TO = re.compile(rf"\b(?:from|ex)\s+({_NAME})\s+(?:to|→|->|until)\s+(?:the\s+)?({_NAME}){_END}", _I)
_TO_FROM = re.compile(rf"\bto\s+({_NAME})\s+from\s+({_NAME}){_END}", _I)
_ORIGIN = re.compile(
    r"(?m)(?:^|[,;|]|\s{2})[ \t>*\-•]*(?:pol|port of loading|loading port|origin(?: port| city| country)?|place of (?:receipt|loading)|pick[\s-]?up"
    r"(?: from| address| location| point)?|collection(?: from| address)?|from|airport of departure|aol|ship from)[ \t]*[:=\-–][ \t]*([^\n;|]{2,90})",
    _I,
)
_DESTINATION = re.compile(
    r"(?m)(?:^|[,;|]|\s{2})[ \t>*\-•]*(?:pod|port of discharge|discharge port|destination(?: port| city| country)?|place of delivery|final destination"
    r"|deliver(?:y)?(?: to| address| location| point)?|to|airport of (?:destination|arrival)|aod|ship to)[ \t]*[:=\-–][ \t]*([^\n;|]{2,90})",
    _I,
)
_PAIR = re.compile(r"(?<![\w-])([^\W\d_][\w .,']{1,40}?)\s*(?:→|->|=>|>|/|\bto\b|–|-)\s*([^\W\d_][\w .,']{1,40})", _I)


def _labelled(pattern: re.Pattern, text: str) -> Optional[tuple[Place, str]]:
    for m in pattern.finditer(text):
        raw = m[1].strip()
        if "@" in raw or "<" in raw:  # the From: and To: lines of a forwarded mail
            continue
        raw = re.split(r"\s{3,}|\s+(?:pod|destination|to)\s*[:=]", raw, flags=_I)[0].strip(" ,")
        found = place(raw) or place(raw.split(",")[0])
        if found:
            return found, squash(raw)
    return None


def lane(text: str) -> tuple[Optional[tuple[Place, str]], Optional[tuple[Place, str]]]:
    """(origin, destination), each as (place, exact words)."""
    origin, destination = _labelled(_ORIGIN, text), _labelled(_DESTINATION, text)
    if origin and destination:
        return origin, destination
    for pattern, swapped in ((_FROM_TO, False), (_TO_FROM, True)):
        for m in pattern.finditer(text):
            a, b = place(m[1]), place(m[2])
            if swapped:
                a, b, m1, m2 = b, a, m[2], m[1]
            else:
                m1, m2 = m[1], m[2]
            # Two names nobody has heard of could be people: "from Ahmed to Sara".
            if a and b and (a.known or b.known):
                return origin or (a, squash(m1)), destination or (b, squash(m2))
    for line in text.split("\n"):
        for m in _PAIR.finditer(line):
            a, b = _known_tail(m[1]), _known_head(m[2])
            if a and b and a[0] != b[0]:
                return origin or a, destination or b
    if not origin:
        origin = _single(
            r"\b(?:from|ex|origin|loading (?:in|at)|pick(?:ed)?[\s-]?up (?:in|at|from)|collect(?:ion|ed)? (?:in|at|from))\s+",
            text,
        )
    if not destination:
        destination = _single(
            r"\b(?:to|destination|deliver(?:y|ed)?(?: to| in| at)?|arriving (?:in|at)|import(?:ed)? (?:in)?to|into)\s+",
            text,
        )
    if origin and destination and origin[0] == destination[0]:
        destination = None
    return origin, destination


def _known_tail(text: str) -> Optional[tuple[Place, str]]:
    """The longest known place at the end of some words: "Rate request Shanghai"."""
    words = text.split()
    for start in range(max(0, len(words) - 4), len(words)):
        candidate = " ".join(words[start:]).strip(" ,.")
        found = place(candidate)
        if found and found.known:
            return found, candidate
    return None


def _known_head(text: str) -> Optional[tuple[Place, str]]:
    words = text.split()
    for end in range(min(4, len(words)), 0, -1):
        candidate = " ".join(words[:end]).strip(" ,.")
        found = place(candidate)
        if found and found.known:
            return found, candidate
    return None


def _single(before: str, text: str) -> Optional[tuple[Place, str]]:
    for m in re.finditer(before + r"(?:the\s+)?(?:port of\s+)?", text, _I):
        after = re.split(r"[\n.;:!?|]", text[m.end() : m.end() + 60])[0]
        if after[:1].isupper() and (found := _known_head(after)):
            return found
    return None


# --- A whole request --------------------------------------------------------------------


@dataclass
class Reading:
    """fields holds column values for a quote; hits says where each one came from."""

    fields: dict[str, Any] = field(default_factory=dict)
    hits: dict[str, Hit] = field(default_factory=dict)
    items: list[dict] = field(default_factory=list)
    kind: str = "freight"

    def put(self, name: str, hit: Optional[Hit]) -> None:
        if hit is not None and name not in self.fields:
            self.fields[name], self.hits[name] = hit.value, hit


def _mode(text: str, equipment: bool, codes: bool) -> Optional[Hit]:
    first: Optional[tuple[int, str, str]] = None
    for mode, pattern in _MODES.items():
        if (m := re.search(pattern, text, _I)) and (first is None or m.start() < first[0]):
            first = (m.start(), mode, squash(m[0]))
    if first:
        return Hit(first[1], first[2], 0.85)
    if equipment:
        return Hit("sea", "", 0.6)
    return Hit("air", "", 0.5) if codes else None


_ITEM = re.compile(
    r"(?m)^[ \t>*\-•\d.)]*?(?P<q>\d[\d,]{0,8})\s*(?:x\s*)?(?P<u>pcs|pieces?|units?|nos?|sets?|pairs?|rolls?|boxes|cartons?|kgs?|m|meters?|metres?|ltrs?|litres?)"
    r"\.?\s+(?:of\s+)?(?P<d>[A-Za-z][^\n]{2,200})$",
    _I,
)
_ITEM_AFTER = re.compile(
    r"(?m)^[ \t>*\-•\d.)]*?(?P<d>[A-Za-z][^\n:]{2,150}?)\s*(?:[:\-–x×,|]|\bqty\b)[ \t]*(?:qty[ \t:]*)?(?P<q>\d[\d,]{0,8})\s*(?P<u>pcs|pieces?|units?|nos?|sets?|pairs?|rolls?|boxes)\b",
    _I,
)
_ITEM_INLINE = re.compile(
    r"\b(?:price|quote|quotation|cost|need|order|supply|buy|purchase|looking for|offer)\b[^\n.]{0,25}?\b(?P<q>\d[\d,]{0,8})\s*"
    r"(?P<u>pcs|pieces?|units?|nos?|sets?|pairs?|rolls?|boxes)\.?\s+(?:of\s+)?(?P<d>[A-Za-z][^\n.,;?]{2,100})",
    _I,
)


def supply_items(text: str) -> list[dict]:
    found, seen = [], set()
    for pattern in (_ITEM, _ITEM_AFTER, _ITEM_INLINE):
        for m in pattern.finditer(text):
            quantity = parse_number(m["q"])
            description = squash(m["d"]).strip(" -–,.;")
            if not quantity or description.lower() in seen or _GENERIC.match(description):
                continue
            seen.add(description.lower())
            sku = re.search(
                r"\b(?:sku|part|p/n|model|ref)\s*(?:no\.?|number)?\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{2,30})\b",
                description,
                _I,
            )
            unit = m["u"].lower().rstrip(".")
            unit = "pcs" if re.match(r"pc|piece|unit|nos?$", unit) else unit.rstrip("s") if unit != "boxes" else "box"
            found.append(
                {"description": description[:1000], "sku": sku[1] if sku else None, "quantity": quantity, "unit": unit}
            )
        if found:
            break
    return found[:50]


_CUSTOMS = re.compile(
    r"\bcustoms? (?:clearance|broker\w*|clearing|formalities)\b|\bclear(?:ance of|ing)?\b[^.\n]{0,40}\b(?:through|at|with) customs\b"
    r"|\bclearing agent\b|\bimport clearance\b|\bexport clearance\b|\bimport dut(?:y|ies)\b",
    _I,
)
_CUSTOMS_TROUBLE = re.compile(
    r"\bcustoms? (?:(?:has|have|is|are) )?(?:stopped|held|holding|rejected|refused|flagged|hold|inspection|query)\b"
    r"|\b(?:held|stuck|stopped) (?:at|by|in) customs\b",
    _I,
)
_NEWS_ON = re.compile(
    r"\b(?:any )?(?:news|updates?|status) (?:on|of|for|about) (?:(?:our|the|my) )?(?:shipment |order |container |booking )?"
    r"(?=[A-Z0-9/\-]*\d{3})[A-Z0-9/\-]{4,30}",
    _I,
)
_TRANSPORT = re.compile(
    r"\bfreight\b|\bdoor[\s-]to[\s-](?:door|port)\b|\bshipping (?:cost|rate|quote)\b|\btransport(?:ation)?\b|\bpick[\s-]?up from\b|\bfcl\b|\blcl\b"
    r"|\bship(?:ment|ping)? from\b|\brates? from\b",
    _I,
)


def read_request(text: str, today: Optional[date] = None) -> Reading:
    r = Reading()
    text = tidy(text[:60_000])
    origin, destination = lane(text)
    for name, found in (("origin", origin), ("destination", destination)):
        if found:
            where, words = found
            sure = 0.85 if where.known else 0.6
            r.put(name, Hit(where.city[:255], words, sure) if where.city else None)
            r.put(f"{name}_country", Hit(where.country, words, sure) if where.country else None)
    r.put("equipment", containers(text))
    r.put("weight_kg", parse_weight(text))
    r.put("volume_cbm", parse_volume(text))
    if m := _DIMENSIONS.search(text):
        r.put("dimensions", Hit(squash(m[0]), squash(m[0]), 0.8))
    if m := _PACKAGES.search(text):
        r.put("packages", Hit(squash(m[0]), squash(m[0]), 0.75))
    if m := _INCOTERM.search(text):
        term = {"EX WORKS": "EXW", "EX-WORKS": "EXW", "CNF": "CFR", "C&F": "CFR", "C+F": "CFR"}.get(
            m[0].upper(), m[0].upper()
        )
        r.put("incoterm", Hit(term, m[0], 0.9))
    if codes := list(dict.fromkeys(squash(m) for m in _HS.findall(text))):
        r.put("hs_code", Hit(", ".join(codes)[:100], codes[0], 0.9))
    r.put("commodity", commodity(text))
    r.put("ready_on", _date_after(_READY, text, today))
    if "ready_on" not in r.fields and (
        m := re.search(r"\b(?:cargo |goods |shipment )?(?:is |are )?ready (?:now|immediately|to ship)\b", text, _I)
    ):
        r.put("ready_on", Hit(today or utcnow().date(), squash(m[0]), 0.6))
    for m in _VALUE.finditer(text):
        money = find_money(text[m.end() : m.end() + 40].split("\n")[0])
        if money:
            words = squash(text[m.start() : m.end() + money[0].end])
            r.put("cargo_value", Hit(money[0].amount, words, 0.8))
            r.put("cargo_currency", Hit(money[0].currency, words, 0.8))
            break
    if m := _HAZARD.search(text):
        if not re.search(
            r"\b(?:non|not|no|isn't|without)\b[\s\-a-z]{0,12}$", text[max(0, m.start() - 20) : m.start()], _I
        ):
            r.put("hazardous", Hit(True, squash(m[0]), 0.85))
    if m := _TEMPERATURE.search(text):
        r.put("temperature", Hit(squash(m[0]), squash(m[0]), 0.8))
    codes = all(re.fullmatch(r"[A-Z]{3}", found[1]) for found in (origin, destination) if found) and bool(
        origin and destination
    )
    mode = _mode(text, "equipment" in r.fields, codes)
    if mode:
        r.put(
            "mode",
            mode
            if mode.evidence
            else mode._replace(evidence=r.hits["equipment"].evidence if "equipment" in r.hits else origin[1]),
        )
    for pattern, name in _SERVICES:
        if m := re.search(pattern, text, _I):
            r.put("service", Hit(name, squash(m[0]), 0.85))
            break

    if _CUSTOMS.search(text) and not (_TRANSPORT.search(text) or (origin and destination)):
        r.kind = "customs"
    elif not any(k in r.fields for k in ("origin", "destination", "equipment", "volume_cbm", "mode")):
        r.items = supply_items(text)
        if r.items:
            r.kind = "supply"
    return r


# --- Vendor prices ----------------------------------------------------------------------

_DECLINE = re.compile(
    r"\b(?:un(?:able|fortunately (?:we )?(?:can(?:no|')t|are not able)) (?:to )?(?:quote|offer|assist|help|support|handle|provide|serve)?"
    r"|(?:can(?:no|')t|can not|could not|couldn't|won't|will not|not able to|not in a position to|do not|don't)\s+(?:be able to\s+)?"
    r"(?:quote|offer|assist|help|support|handle|provide (?:a |any )?(?:rate|quote|price)s?|serve|cover|do this)"
    r"|regret(?:fully)?\b[^.\n]{0,60}\b(?:unable|cannot|can't|not|decline)|(?:have to|must|will|would like to) decline|declin(?:e|ing) (?:to|this|the)"
    r"|no (?:space|capacity|service|rates?) (?:available|on|for|at)|(?:pass|passing) on this|not our (?:trade|lane|business)|outside (?:of )?our (?:scope|network|coverage)"
    r"|not (?:interested|serving|covering)|fully booked)\b",
    _I,
)
_TOTAL = re.compile(r"\b(?:grand\s+|sub\s*)?total\b|\ball[\s-]?in(?:clusive)?\b|\bsum\b|\blump\s?sum\b", _I)
_NOT_A_CHARGE = re.compile(
    r"\bfree (?:time|days?)\b|\btransit\b|\bvalue\b|\bdemurrage\b|\bdetention\b|\bstorage\b|\bper day\b|/day\b|\bturnover\b|\binsured\b"
    r"|\bdeposit\b|\bpreviously\b",
    _I,
)
# Extras that may or may not apply. The same words can also follow the price itself: "USD 1,250 subject to space".
_CONDITIONAL = re.compile(
    r"\bif (?:any|required|needed|applicable)\b|\boptional\b|\bsubject to\b|\bat cost\b|\bexcluding\b|\bexcluded\b|\bnot included\b"
    r"|\binstead of\b",
    _I,
)
_ONLY_SIZE = re.compile(
    rf"^(?:per|for|/|a|an|one|1|x|rate|price|ocean freight|o/f|freight|[\s\-:])*(?:20|40|45)\s*(?:'|’|ft|feet)?\s*[-\s]*(?:{_BOX})?\s*(?:containers?|cntr)?$",
    _I,
)
_CARRIERS = [
    *(
        "Maersk",
        "MSC",
        "CMA CGM",
        "Hapag-Lloyd",
        "Hapag Lloyd",
        "COSCO",
        "Evergreen",
        "HMM",
        "Yang Ming",
        "ZIM",
        "OOCL",
        "PIL",
    ),
    *(
        "Ocean Network Express",
        "Wan Hai",
        "SITC",
        "KMTC",
        "Emirates SkyCargo",
        "Emirates",
        "Qatar Airways",
        "Etihad",
        "Saudia",
    ),
    *(
        "Turkish Airlines",
        "Lufthansa Cargo",
        "Lufthansa",
        "Cathay Pacific",
        "Cargolux",
        "Singapore Airlines",
        "Korean Air",
    ),
    *(
        "FlyDubai",
        "Air China",
        "China Southern",
        "China Eastern",
        "Ethiopian",
        "KLM",
        "Air France",
        "British Airways",
        "Flynas",
    ),
    *("DHL", "FedEx", "UPS", "Aramex", "DB Schenker", "Kuehne+Nagel", "DSV"),
]


@dataclass
class Offer:
    declined: bool = False
    decline_reason: Optional[str] = None
    currency: Optional[str] = None
    lines: list[dict] = field(default_factory=list)
    evidence: Optional[str] = None
    transit_days: Optional[int] = None
    free_days: Optional[int] = None
    valid_until: Optional[date] = None
    carrier: Optional[str] = None
    routing: Optional[str] = None
    notes: Optional[str] = None


def _segments(text: str) -> Iterator[str]:
    """One charge each: lines, and the parts of "O/F USD 1,850 + THC USD 200" and "USD 850 all in, 2 days transit"."""
    for line in text.split("\n"):
        parts = re.split(
            r";|\s\+\s|\splus\s|,\s+(?=[A-Za-z]|\d+(?:\s*-\s*\d+)?\s*(?:days?|hours?|hrs?)\b)|\sand\s(?=[^.]*\d)|\.\s+(?=[A-Z])",
            line,
        )
        yield from (p.strip(" \t*•>-") for p in parts if p.strip(" \t*•>-"))


def _charge_label(segment: str, money: Money) -> str:
    before = segment[: money.start]
    after = segment[money.end :]
    label = re.split(r"[.!?]\s", before)[-1]
    label = re.sub(r"[\s:=\-–|@.]+$", "", label).strip(" *•-–|:\t")
    label = re.sub(
        r"^(?:\d+[.)]\s*)?(?:(?:our|the|we|can|offer|quote|you|is|are|at|will|be|as|follows?|please|find|best|below|for|and|hi|hello|dear)\b[\s,:]*)+",
        "",
        label,
        flags=_I,
    )
    label = re.sub(r"\s+(?:is|are|at|of|will be|would be|comes to)$", "", label, flags=_I).strip(" :-–|")
    unit = re.match(r"\s*(?:/\-)?\s*((?:/|per\s)\s*[\w'’ ]{1,18})", after)
    if re.search(r"\b(?:do|this|it|you|we|can|have|offered)\b", label, _I):
        label = ""  # a sentence, not the name of a charge
    elif not re.search(r"[A-Za-z][/&.]?[A-Za-z]", label):
        words = re.sub(r"^\W*(?:/-)?\W*(?:for|is|as)?\s*", "", after).split(".")[0]
        label = "" if unit else squash(words)[:60]
    if unit:
        label = f"{label or 'Freight'} {squash(unit[1])}"
    label = squash(label.replace("|", " ")).strip(" ,()")
    return (label[:1].upper() + label[1:])[:200]


Charge = tuple[str, Money, str]  # label, amount, exact words


def charges(text: str) -> tuple[list[Charge], list[Charge]]:
    """(charges, totals)"""
    lines, totals = _charges(text, _CONDITIONAL)
    return (lines, totals) if lines or totals else _charges(text, None)


def _charges(text: str, leave_out: Optional[re.Pattern]) -> tuple[list[Charge], list[Charge]]:
    lines, totals = [], []
    currencies = [m.currency for m in find_money(text)]
    default = max(set(currencies), key=currencies.count) if currencies else None
    for segment in _segments(text):
        found = find_money(segment)
        if not found and default:
            # "THC: 150" under a heading that says the currency.
            m = re.fullmatch(rf"([A-Za-z][A-Za-z /&().\-]{{1,60}}?)\s*[:=|\t–-]+\s*({NUMBER})\s*(?:/-)?", segment)
            amount = parse_number(m[2], thousands_dot=True) if m else None
            if m and amount and not (1990 <= amount <= 2100 and "," not in m[2]):
                found = [Money(default, amount, m.start(2), m.end(2))]
        if not found or _NOT_A_CHARGE.search(segment) or (leave_out and leave_out.search(segment)):
            continue
        # "2 x USD 500 = USD 1,000": the last amount is the result.
        money = found[-1] if "=" in segment else found[0]
        if money.amount <= 0:
            continue
        label = _charge_label(segment, money)
        (totals if _TOTAL.search(segment) else lines).append((label or "Freight", money, segment))
    return lines, totals


def _size_of(text: str) -> Optional[str]:
    m = re.search(r"(?<!\d)(20|40|45)", text)
    return m[1] if m else None


def unit_notes(labels: Iterable[str], equipment: Optional[str]) -> list[str]:
    """Amounts are kept as written, so say when one still has to be multiplied."""
    joined = " | ".join(labels)
    notes = []
    if m := re.search(r"(?:/|\bper )\s*(kgs?|cbm|w/m|m3|tons?|tonnes?|mt)\b", joined, _I):
        notes.append(f"This price is per {m[1].lower()}, not for the whole shipment.")
    boxes = sum(int(n) for n in re.findall(r"(\d+) x ", equipment or ""))
    if boxes > 1 and re.search(r"(?:/|\bper )\s*(?:(?:20|40|45)|container|cntr|box|unit)", joined, _I):
        notes.append(f"This price is per container, and the request is for {equipment}.")
    return notes


def _days(patterns: Iterable[str], text: str) -> Optional[int]:
    for pattern in patterns:
        if m := re.search(pattern, text, _I):
            days = int(m[1])
            if days <= 365:
                return days
    return None


def read_offer(text: str, today: Optional[date] = None, equipment: Optional[str] = None) -> Optional[Offer]:
    """None when there is neither a price nor a clear no."""
    today = today or utcnow().date()
    text = tidy(text[:30_000])
    lines, totals = charges(text)
    decline = _DECLINE.search(text)
    if not lines and not totals:
        if not decline:
            return None
        sentence = next((s for s in re.split(r"(?<=[.!?])\s+|\n", text) if decline[0] in s), decline[0])
        return Offer(declined=True, decline_reason=squash(sentence)[:255], evidence=squash(sentence)[:500])

    notes = []
    offer = Offer()
    sizes = [_size_of(label) if _ONLY_SIZE.match(label) else None for label, _, _ in lines]
    if len(lines) > 1 and all(sizes) and len(set(sizes)) > 1:
        # A price per container size is a choice, not a sum.
        wanted = _size_of((equipment or "").split("x")[-1])
        keep = sizes.index(wanted) if wanted in sizes else 0
        notes += [
            f"Also offered: {label} {m.currency} {m.amount:,.2f}" for i, (label, m, _) in enumerate(lines) if i != keep
        ]
        lines = [lines[keep]]
    every = lines or totals
    currencies = [m.currency for _, m, _ in every]
    offer.currency = max(dict.fromkeys(currencies), key=currencies.count)
    if totals and (total := totals[-1])[1].currency == offer.currency:
        same = round(sum(m.amount for _, m, _ in lines if m.currency == offer.currency), 2)
        if not lines or abs(same - total[1].amount) > 0.01:
            if lines:
                notes.append(
                    "Broken down as: " + "; ".join(f"{label} {m.currency} {m.amount:,.2f}" for label, m, _ in lines)
                )
            label = "All-in rate" if re.search(r"all[\s-]?in", total[2], _I) else "Total as quoted"
            lines = [(label, total[1], total[2])]
    elif not lines:
        lines = totals
    other = [(label, m) for label, m, _ in lines if m.currency != offer.currency]
    if other:
        notes.append(
            "In another currency, not in the total: " + "; ".join(f"{x} {m.currency} {m.amount:,.2f}" for x, m in other)
        )
    kept = [(label, m, words) for label, m, words in lines if m.currency == offer.currency]
    offer.lines = [{"label": label, "amount": m.amount} for label, m, _ in kept]
    notes += unit_notes((x["label"] for x in offer.lines), equipment)
    offer.evidence = "\n".join(squash(words) for _, _, words in kept)[:1000]
    for name, value in read_terms(text, today).items():
        setattr(offer, name, value)
    offer.notes = "\n".join(notes)[:2000] or None
    return offer


def read_terms(text: str, today: Optional[date] = None) -> dict[str, Any]:
    """The conditions around a price."""
    today = today or utcnow().date()
    terms: dict[str, Any] = {}
    span = r"(?:\d{1,3}\s*(?:-|–|to)\s*)?(\d{1,3})\s*(?:calendar |working |business )?days?"
    if days := _days(
        [rf"\b(?:transit(?:\s*time)?|t/?t|sailing time)\b[^\d\n]{{0,25}}{span}", rf"\b{span}\s*(?:of\s+)?transit\b"],
        text,
    ):
        terms["transit_days"] = days
    if days := _days(
        [
            r"\b(\d{1,3})\s*free\s+days?\b",
            rf"\bfree\s*(?:time|days?|demurrage|detention|period)\b[^\d\n]{{0,25}}{span}",
            rf"\b{span}\s*(?:of\s+)?(?:combined\s+)?(?:free|(?:demurrage|detention)[\w /&]{{0,20}}free)\b",
        ],
        text,
    ):
        terms["free_days"] = days
    if m := re.search(r"\bvalid(?:ity)?\b[^\d\n]{0,15}(\d{1,3})\s*(?:calendar )?days?\b", text, _I):
        terms["valid_until"] = today + timedelta(days=min(int(m[1]), 365))
    elif hit := _date_after(re.compile(r"\b(?:valid(?:ity)?|offer expires|expir(?:es|y))\b", _I), text, today):
        terms["valid_until"] = hit.value
    if m := re.search(r"(?m)\b(?:carrier|shipping line|airline)\s*[:=\-]\s*([^\n,;]{2,60})", text, _I):
        terms["carrier"] = re.split(r"\s+(?:via|from|with|-)\s|\(", squash(m[1]))[0].strip(" .")
    else:
        for name in _CARRIERS:
            if re.search(rf"\b{re.escape(name)}\b", text, 0 if len(name) <= 4 else _I):
                terms["carrier"] = name
                break
    if m := re.search(
        r"\b(?:direct (?:service|sailing|flight|vessel)|(?:service|routing|flight)\s*[:=]?\s*direct)\b", text, _I
    ):
        terms["routing"] = "Direct"
    else:
        for m in re.finditer(r"\bvia\s+(?:port of\s+)?", text, _I):
            if found := _known_head(re.split(r"[\n.;:!?|]", text[m.end() : m.end() + 40])[0]):
                terms["routing"] = f"Via {found[0].city or found[0].country}"
                break
    return terms


# --- Invoices ---------------------------------------------------------------------------


@dataclass
class InvoiceData:
    number: str
    currency: str
    lines: list[dict]
    total: float
    issued_on: Optional[date] = None
    due_on: Optional[date] = None
    evidence: Optional[str] = None


_INVOICE_NO = re.compile(
    r"\binv(?:oice)?\b(?=\.?\s*(?:no\.?|number|num|ref(?:erence)?|#|№)?\s*[:#.\-]*\s*#?\s*([A-Z0-9][A-Z0-9/\-_.]{1,40}))",
    _I,
)
_DUE_TOTAL = re.compile(
    r"\b(?:grand total|total (?:amount )?(?:due|payable)|amount due|balance due|total payable|net payable|invoice total|total)\b",
    _I,
)


def invoice_number(text: str) -> Optional[str]:
    for m in _INVOICE_NO.finditer(text):
        number = m[1].rstrip(".-/_")
        if sum(c.isdigit() for c in number) >= 2 and not re.fullmatch(r"\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4}", number):
            return number
    return None


def read_invoice(text: str, today: Optional[date] = None) -> Optional[InvoiceData]:
    text = tidy(text[:60_000])
    number = invoice_number(text)
    if not number:
        return None
    lines, _ = charges(text)
    totals = []
    currencies = [m.currency for m in find_money(text)]
    default = max(dict.fromkeys(currencies), key=currencies.count) if currencies else None
    for m in _DUE_TOTAL.finditer(text):
        rest = text[m.end() : m.end() + 70]
        money = find_money(rest)
        if money:
            totals.append((money[0].currency, money[0].amount, squash(text[m.start() : m.end() + money[0].end])))
        elif (
            default
            and (n := re.match(rf"[^\d\n]{{0,20}}\n?\s*({NUMBER})", rest))
            and (amount := parse_number(n[1], thousands_dot=True))
        ):
            totals.append((default, amount, squash(m[0] + n[0])))
    if totals:
        currency, total, words = max(totals, key=lambda t: t[1])  # the biggest one includes the tax
    elif lines:
        currency = lines[0][1].currency
        total, words = round(sum(m.amount for _, m, _ in lines if m.currency == currency), 2), ""
    else:
        return None
    kept = [
        {"label": label, "amount": m.amount} for label, m, _ in lines if m.currency == currency and m.amount <= total
    ]
    issued = _date_after(
        re.compile(r"\b(?:invoice date|date of issue|issue date|issued(?: on)?|dated?)\b", _I), text, today
    )
    due = _date_after(re.compile(r"\b(?:due(?: date| on| by)?|payable by|pay by|payment due)\b", _I), text, today)
    return InvoiceData(
        number=number,
        currency=currency,
        lines=reconcile(kept, total),
        total=total,
        issued_on=issued.value if issued else None,
        due_on=due.value if due and not (issued and due.value < issued.value) else None,
        evidence=words or None,
    )


def reconcile(lines: Sequence[dict], total: float) -> list[dict]:
    """Lines that add up to the total. What was not itemised is said, not hidden."""
    lines = [dict(line) for line in lines]
    gap = round(total - sum(line["amount"] for line in lines), 2)
    if not lines or gap < 0:
        return [{"label": "Total as billed", "amount": total}]
    return [*lines, {"label": "Not itemised", "amount": gap}] if gap > 0.01 else lines


# --- What a mail is about ---------------------------------------------------------------

_ASKS_PRICE = re.compile(
    r"\b(?:rfq|quotations?|request for (?:a )?(?:quote|quotation|rates?|price|proposal)|price (?:request|enquiry|inquiry)|(?:rate|freight|quote|shipping) (?:request|enquiry|inquiry)"
    r"|(?:send|give|share|provide|get|need|want|require|advise|have|offer|appreciate|like|request|looking for)\b[^.\n?]{0,45}\b(?:quote|quotes|rates?|prices?|pricing|best offer|costs?)"
    r"|(?:freight|shipping|transport|trucking) (?:quote|rates?|charges?|costs?)|how much (?:would|to|for|is|does|will)|cost (?:of|for|to) (?:ship|mov|send|transport|clear|deliver)\w*"
    r"|(?:please|kindly|can you|could you) (?:quote|arrange (?:a |the )?(?:shipment|pick|transport|truck|container))|need to (?:ship|move|transport|clear)|want to (?:ship|move|import|export)"
    r"|(?:book|booking for) (?:a |an |\d+ ?x? ?)?(?:shipment|container|truck|\d{2}))\b",
    _I,
)
_ASKS_STATUS = re.compile(
    r"\bwhere(?:'s| is| are)\b[^.\n?]{0,40}\b(?:shipment|container|cargo|order|goods|consignment|delivery|truck|vessel)\b"
    r"|\b(?:status|update|news|progress|eta|whereabouts)\b[^.\n?]{0,40}\b(?:shipment|container|cargo|order|consignment|delivery|b/?l|awb|S-\d{3,})\b"
    r"|\b(?:shipment|container|cargo|order|consignment|delivery|S-\d{3,})\b[^.\n?]{0,40}\b(?:status|update|eta)\b"
    r"|\bwhen (?:will|does|can|is)\b[^.\n?]{0,50}\b(?:arriv\w*|deliver\w*|dispatch\w*|clear\w*|reach|sail\w*|depart\w*)\b"
    r"|\bhas\b[^.\n?]{0,40}\b(?:arrived|cleared|departed|sailed|been delivered|shipped)\b[^.\n]{0,20}\?|\btrack(?:ing)?\s+(?:my|our|the|number|status|update)\b",
    _I,
)
_ABOUT_INVOICE = re.compile(
    r"\b(?:attached|find|enclosed|sending|please pay|overdue|outstanding|unpaid)\b[^.\n]{0,50}\b(?:invoices?|statement of account)\b"
    r"|\binvoices?\b[^.\n]{0,40}\b(?:attached|enclosed|for (?:payment|shipment|job)|is due|overdue|outstanding)\b|\binvoice\s*(?:no|number|#)|\bpayment (?:reminder|due|overdue)\b"
    r"|^\s*(?:re:\s*)?(?:tax |freight )?invoice\b",
    _I | re.MULTILINE,
)
_DOCUMENT_WORDS = re.compile(
    r"\b(?:b/?l|bills? of lading|air ?waybills?|awb|packing lists?|commercial invoices?|certificates? of origin|coo|shipping documents?|customs declaration"
    r"|proof of delivery|pod|documents?|telex release|arrival notice)\b",
    _I,
)
_ATTACHED = re.compile(r"\b(?:attach(?:ed|ment|ing)|enclosed|herewith|please find|pfa)\b", _I)
_SPAM = re.compile(
    r"\b(?:unsubscribe|view (?:this email )?in (?:your )?browser|seo (?:services?|expert|ranking)|backlinks?|web ?site (?:re)?design|digital marketing|guest post"
    r"|lottery|you have won|crypto(?:currency)?|bitcoin|casino|forex|loan offer|weight loss|viagra|increase your (?:sales|traffic|followers)|mailbox (?:is )?(?:full|quota)"
    r"|verify your (?:account|password|mailbox)|click here to (?:claim|verify)|limited[- ]time offer|webinar|newsletter|email list|leads? database)\b",
    _I,
)
_URGENT = re.compile(
    r"\b(?:urgent(?:ly)?|asap|as soon as possible|immediate(?:ly)?|emergency|critical|top priority|by today|before (?:end of )?today|stuck|on hold|held (?:at|by)"
    r"|missed (?:the )?(?:vessel|flight|cut)|demurrage|deadline today|right away)\b",
    _I,
)
_THANKS = re.compile(
    r"^(?:(?:hi|hello|dear)\b[^\n]{0,40}\n)?\W*(?:(?:many |thanks?|thank you|thx|noted|ok(?:ay)?|well received|received|perfect|great|got it|confirmed|understood|appreciated?|with thanks|sure)"
    r"\b[^\n?]{0,60}[\s.!]*){1,3}(?:(?:best|kind|warm)? ?regards[\s\S]{0,200})?$",
    _I,
)


@dataclass
class Triage:
    category: str = "other"
    summary: Optional[str] = None
    priority: str = "normal"
    label: Optional[str] = None
    confidence: float = 0.5
    reason: str = ""
    needs_reply: bool = True


def match_label(text: str, labels: Iterable[Any]) -> Optional[str]:
    """The label whose own words turn up most. labels: anything with name and keywords."""
    best, score = None, 0
    for label in labels:
        words = [w for w in [label.name.replace("_", " "), *(label.keywords or [])] if w and len(w.strip()) > 1]
        hits = sum(bool(re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", text, _I)) for w in set(words))
        if hits > score:
            best, score = label.name, hits
    return best


_GREETING = re.compile(
    r"^(?:hi|hello|dear|good (?:morning|afternoon|evening|day)|greetings|hey|salam|to whom|sir|madam)\b", _I
)


def first_sentence(text: str, limit: int = 140) -> Optional[str]:
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
        sentence = squash(sentence).strip(" -*>|_")
        polite = re.match(r"^(?:hope|trust|i hope|we hope|thank you for your (?:mail|email))\b", sentence, _I)
        if len(sentence) > 12 and not polite and not (_GREETING.match(sentence) and len(sentence) < 45):
            return sentence if len(sentence) <= limit else sentence[: limit - 1].rsplit(" ", 1)[0] + "…"
    return None


def describe(kind: str, fields: dict[str, Any], items: Sequence[dict] = ()) -> Optional[str]:
    """ "2 x 40HC, ceramic tiles, Shanghai to Jeddah" """
    if items:
        more = f" and {len(items) - 1} more" if len(items) > 1 else ""
        return f"{items[0]['quantity']:g} {items[0]['unit']} {items[0]['description'][:60]}{more}"
    size = fields.get("equipment") or (f"{fields['weight_kg']:,.0f} kg" if fields.get("weight_kg") else None)
    a = fields.get("origin") or fields.get("origin_country")
    b = fields.get("destination") or fields.get("destination_country")
    route = f"{a} to {b}" if a and b else f"from {a}" if a else f"to {b}" if b else None
    what = fields.get("commodity")
    return ", ".join(p for p in (size, what[:60] if what else None, route) if p) or None


def triage(
    subject: str,
    text: str,
    *,
    reading: Optional[Reading] = None,
    is_partner: bool = False,
    known: bool = False,
    expects_rate: bool = False,
    has_files: bool = False,
    file_types: Sequence[str] = (),
    automatic: bool = False,
    labels: Iterable[Any] = (),
) -> Triage:
    text = tidy(text[:60_000])
    both = f"{subject}\n{text}"
    reading = reading or read_request(both)
    t = Triage(label=match_label(both, labels), summary=first_sentence(text) or squash(subject)[:140] or None)
    urgent = _URGENT.search(both)
    asks_price, asks_status = _ASKS_PRICE.search(both), _ASKS_STATUS.search(both) or _NEWS_ON.search(both)
    details = {k for k in reading.fields if k not in ("mode", "service", "hazardous", "ready_on")}
    lane_known = any(k.startswith("origin") for k in details) and any(k.startswith("destination") for k in details)

    def set_(category: str, confidence: float, reason: str) -> Triage:
        t.category, t.confidence, t.reason = category, confidence, reason
        t.priority = "urgent" if urgent and category != "spam" else t.priority
        if urgent and category != "spam":
            t.reason += f' Marked urgent because it says "{squash(urgent[0]).lower()}".'
        return t

    if automatic:
        t.priority, t.needs_reply = "low", False
        t.category, t.confidence, t.reason = "other", 0.9, "Sent by a system, not a person."
        return t
    spam = _SPAM.findall(both)
    if spam and not known and not is_partner and not (lane_known or asks_status or (asks_price and details)):
        t.priority, t.needs_reply = "low", False
        return set_("spam", 0.9 if len(spam) > 1 else 0.7, f'Reads like advertising ("{squash(spam[0]).lower()}").')
    if len(text) < 300 and _THANKS.match(text.strip()) and "?" not in text:
        t.needs_reply = False
        t.priority = "low"
        t.category, t.confidence, t.reason = "other", 0.75, "A short thank-you or confirmation."
        return t

    invoice_file, offer = "vendor_invoice" in file_types, None
    if expects_rate:
        offer = read_offer(text)
        if offer:
            t.needs_reply = False
            t.summary = (
                "Cannot quote this one."
                if offer.declined
                else f"Quotes {offer.currency} {sum(x['amount'] for x in offer.lines):,.2f}."
            )
            return set_("rate_reply", 0.85, "An answer to our rate request.")
    if is_partner and (invoice_file or _ABOUT_INVOICE.search(both)):
        return set_("invoice", 0.85, "A bill from a vendor.")
    if expects_rate and has_files:
        return set_("rate_reply", 0.6, "From a vendor we asked for a rate; the price may be in the attachment.")
    if asks_status and not (asks_price and (lane_known or "equipment" in details)):
        return set_("status_check", 0.8, f'Asks about a shipment ("{squash(asks_status[0])[:60]}").')
    if _CUSTOMS.search(both) and reading.kind == "customs":
        t.summary = f"Needs customs clearance: {what}." if (what := describe("customs", reading.fields)) else t.summary
        return set_("customs", 0.75, "Asks for customs clearance.")
    if trouble := _CUSTOMS_TROUBLE.search(both):
        return set_("customs", 0.7, f'Says "{squash(trouble[0]).lower()}".')
    strong = lane_known and len(details) >= 3
    if (asks_price and (details or reading.items or not known)) or strong:
        if not (has_files and _ATTACHED.search(both) and not asks_price and _DOCUMENT_WORDS.search(both)):
            what = describe(reading.kind, reading.fields, reading.items)
            t.summary = f"Wants a quote: {what}." if what else t.summary
            sure = 0.85 if asks_price and lane_known else 0.7 if asks_price and (details or reading.items) else 0.6
            return set_(
                "quote_request",
                sure,
                "Asks for a price." if asks_price else "Describes a shipment with a route and cargo.",
            )
    documents = set(file_types) - {"other", "vendor_invoice"}
    if documents or (has_files and _DOCUMENT_WORDS.search(both)):
        t.needs_reply = "?" in text
        return set_("document", 0.75, "Shipping documents are attached.")
    if _ABOUT_INVOICE.search(both):
        return set_("invoice", 0.65, "Is about an invoice.")
    if "?" in text:
        return set_("question", 0.55, "Asks a question.")
    return set_("other", 0.4, "Did not match any known kind of request.")
