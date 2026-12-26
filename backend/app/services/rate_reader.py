"""Reads a carrier's rate sheet: any Excel, CSV or PDF file that has lanes down the side and prices across.

Every carrier lays theirs out differently and changes it each quarter, so nothing here depends on a fixed template.
It is plain code on purpose: a model may misread a figure, and these figures decide what we quote and what we dispute.
Each price keeps the cell it came from. A row that is not clear is kept with what we did understand and why it is not
clear ("check"), and counts for nothing until a person has put it right.
"""

import csv
import io
import re
import subprocess
import time
import warnings
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Optional

from app.ai import documents, rules
from app.services import pdf_tables, scans
from app.services.invoices import charge_key, known_charge

MAX_ROWS = 5000
MAX_COLS = 60
MAX_TABS = 20
MAX_LANES = 3000
MAX_SECONDS = 20


class Unreadable(ValueError):
    """The message is for the person who chose the file."""


@dataclass
class Reading:
    rows: list[dict[str, Any]] = field(default_factory=list)
    general: list[dict[str, Any]] = field(default_factory=list)  # charges that hold for every lane
    notes: list[str] = field(default_factory=list)  # the small print
    skipped: list[dict[str, Any]] = field(default_factory=list)  # {"tab", "row", "why"}
    currency: Optional[str] = None
    valid_from: Optional[date] = None
    valid_until: Optional[date] = None
    paged: bool = False  # a PDF: rows are lines on a page, and there are no cell names
    scanned: bool = False  # read off a picture

    def where(self, row: int, col: int) -> str:
        return f"line {row}, column {col + 1}" if self.paged else cell_name(row, col)


@dataclass
class _Table:
    """What the headings above a row say. In a PDF a table runs on over the page without repeating them."""

    columns: Optional[dict[int, dict[str, Any]]] = None
    listing: Optional[dict[str, int]] = None
    currency: Optional[str] = None
    before: str = ""


# --- The file as a grid ------------------------------------------------------------------------


def _grids(data: bytes, filename: str, reading: Reading) -> list[tuple[str, list[list[Any]]]]:
    kind = documents._kind(data, filename)
    if kind == "csv":
        text = documents._plain_text(data)
        first = next((line for line in text.splitlines() if line.strip()), "")
        rows = csv.reader(io.StringIO(text), delimiter=max(",;\t|", key=first.count))
        try:
            return [("Sheet", [row[:MAX_COLS] for _, row in zip(range(MAX_ROWS), rows, strict=False)])]
        except csv.Error:
            raise Unreadable("We could not read that file. Save it as an Excel file and try again.") from None
    if kind in ("pdf", "image"):
        return _page_grids(data, kind == "image", reading)
    if kind != "excel":
        if filename.lower().endswith(".xls"):
            raise Unreadable("This is the old Excel format. Open it, save it as .xlsx and upload that.")
        raise Unreadable("Rate sheets need to be Excel (.xlsx), CSV or PDF files, or a photo.")
    import openpyxl

    grids, started = [], time.monotonic()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                for tab in book.worksheets[:MAX_TABS]:
                    if tab.sheet_state != "visible":
                        reading.notes.append(f'The tab "{tab.title}" is hidden in the file and was left out.')
                        continue
                    grid = []
                    for row in tab.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLS, values_only=True):
                        grid.append(list(row))
                        if time.monotonic() - started > MAX_SECONDS:
                            raise Unreadable("That file is too large to read. Remove the tabs you do not need.")
                    grids.append((tab.title, grid))
            finally:
                book.close()
    except Unreadable:
        raise
    except Exception:
        raise Unreadable("That file is damaged or protected with a password.") from None
    return grids


def _page_grids(data: bytes, picture: bool, reading: Reading) -> list[tuple[str, list[list[Any]]]]:
    def heading(cells: list[str]) -> Optional[list[int]]:
        if columns := _header(cells, None):
            return [i for i, c in columns.items() if c["is"] in ("origin", "destination")]
        return [] if _list_header(cells) else None

    try:
        pages = [] if picture else pdf_tables.read(data)
        if sum(len(p.text) for page in pages for line in page.lines for p in line) < 50:
            pages = scans.read(data, picture=picture)
            reading.scanned = True
            reading.notes.append("Read off a picture. Compare the prices with the file before you use them.")
    except scans.NoReader:
        raise Unreadable(
            "This is a picture of a rate sheet, and reading pictures is not set up on this server. Whoever runs it has to "
            "install tesseract-ocr."
        ) from None
    except subprocess.TimeoutExpired:
        raise Unreadable("Reading that picture took too long. Upload only the pages with the rates.") from None
    except pdf_tables.TooLarge:
        raise Unreadable("That file is too large to read. Upload only the pages with the rates.") from None
    except Exception:
        raise Unreadable("That file is damaged or protected with a password.") from None
    reading.paged = True
    return pdf_tables.grids(pages, heading)


def cell_name(row: int, col: int) -> str:
    name, col = "", col + 1
    while col:
        col, rest = divmod(col - 1, 26)
        name = chr(65 + rest) + name
    return f"{name}{row}"


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return " ".join(str(value).split())


# --- What a cell says ---------------------------------------------------------------------------

_NOTHING = re.compile(r"^(?:|-+|–|n\.?/?a\.?|nil|none|no service|on request|tba|tbc|x)$", re.I)
_INCLUDED = re.compile(r"^(?:incl?\.?|included|inclusive|all in)$", re.I)
_CURRENCY = re.compile(r"\b(USD|EUR|GBP|AED|SAR|CNY|RMB|INR|JPY|HKD|SGD|QAR|KWD|BHD|OMR|TRY|CHF|AUD|CAD|PKR)\b|([$€£])")
_TWO_WAYS = re.compile(r"(?<![\d.,])\d{1,3}\.\d{3}(?![\d.,])")
_SIGNS = {"$": "USD", "€": "EUR", "£": "GBP", "RMB": "CNY"}


def amount(value: Any) -> Optional[float]:
    if isinstance(value, bool) or isinstance(value, date):
        return None
    if isinstance(value, int | float):
        return round(float(value), 4) if value >= 0 else None
    text = re.sub(
        r"(?:[A-Z]{3}|[$€£])|\s|/-$|(?:/|per)\s*(?:kgs?|cbm|cntr|container|box|bl|unit|teu)\b.*$",
        "",
        _text(value),
        flags=re.I,
    )
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}|\d+,\d{1,2}", text):  # 1.850,00
        text = text.replace(".", "").replace(",", ".")
    text = re.sub(r",(?=\d{3}\b)", "", text)
    return round(float(text), 4) if re.fullmatch(r"\d+(?:\.\d+)?", text) else None  # fmt: skip


def _unread(value: Any) -> bool:
    """Read off a picture, not sure, and nothing that a price column normally says."""
    text = _text(value)
    return isinstance(value, pdf_tables.Unsure) and not (_NOTHING.match(text) or _INCLUDED.match(text))


def currency_in(text: str) -> Optional[str]:
    m = _CURRENCY.search(text.upper())
    return _SIGNS.get(m[0], m[0]) if m else None


def _day(value: Any) -> Optional[date]:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    hit = rules.parse_date(_text(value)) if value else None
    return hit.value if hit else None


def _days(value: Any) -> Optional[int]:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return int(value) if 0 <= value <= 365 else None
    found = re.findall(r"\d{1,3}", _text(value))
    return int(found[-1]) if found and int(found[-1]) <= 365 else None  # "22-25 days": count on the longer one


def box(text: str) -> Optional[str]:
    """ "40' HQ", "40HC" and "40 High Cube" are "40HC"; "20GP", "20DV" and "20ft" are "20"."""
    m = re.search(r"(?<!\d)(20|40|45)\s*(?:'|’|′|ft\b|feet\b|foot\b)?\s*-?\s*([a-z ]*)", text, re.I)
    if not m:
        return None
    kind = m[2].lower().replace(" ", "")
    for mark, names in (
        ("HC", ("hc", "hq", "high")),
        ("RF", ("rf", "rh", "reef", "re")),
        ("OT", ("ot", "open")),
        ("FR", ("fr", "flat")),
    ):
        if kind.startswith(names):
            return f"{m[1]}{'HC' if mark == 'HC' else mark}"
    return f"{m[1]}HC" if m[1] == "45" else m[1]  # fmt: skip


def city(text: str) -> str:
    """One spelling for a place we know: "CNSHA", "Shanghai, China" and "Port of Shanghai" are all Shanghai."""
    found = rules.place(text)
    return (found.city or found.country or text) if found and found.known else text


def _places(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"[/;\n]|\s&\s|\band\b", text) if p.strip()]
    if len(parts) == 1 and text.count(",") and not rules.place(text):
        parts = [p.strip() for p in text.split(",") if p.strip()]
    return list(dict.fromkeys(city(p)[:120] for p in parts[:12]))


# --- What a column is ------------------------------------------------------------------------------

_COLUMNS = [
    ("origin", r"(?:pol|aol|origin|from|departure)(?: port| airport| city)?|port of loading|loading port|airport of (?:loading|departure)"),
    ("destination", r"(?:pod|aod|destination|dest|to|arrival)(?: port| airport| city)?|port of (?:discharge|destination)|discharge port|airport of (?:discharge|destination)"),
    ("equipment", r"equipment(?: type)?|container(?: type| size)?|cntr(?: type)?|size(?: type)?|type"),
    ("currency", r"currency|curr?|ccy"),
    ("transit", r"(?:transit|t t|tt)(?: time| days)*"),
    ("free", r"(?:free (?:time|days)|(?:demurrage|detention|dem det) free(?: time| days)?)(?: at)?(?: pod| destination| days)*"),
    ("valid_from", r"(?:valid from|effective(?: date| from)?|start(?: date)?|validity from)"),
    ("valid_until", r"(?:valid(?:ity)?(?: until| to| till| thru| through)?|expir\w*(?: date| on)?|effective to|end(?: date)?|validity end)"),
    ("carrier", r"carrier|line|shipping line|airline"),
    ("remarks", r"remarks?|notes?|comments?|conditions?|subject to"),
]  # fmt: skip
_COLUMNS = [(name, re.compile(rf"^(?:{pattern})$")) for name, pattern in _COLUMNS]
_BASE = re.compile(r"\b(?:rate|price|ocean|freight|o f|of|amount|all in|total|tariff|cost)\b")
_BREAK = re.compile(r"^(?:\+|>=?|from|over)?\s*(\d{2,4})\s*(\+)?\s*(kgs?|k)?$", re.I)
_PER_SHIPMENT = {"documentation", "customs", "delivery order", "manifest", "insurance"}


def _per(header: str, label: str, fallback: str) -> str:
    text = header.lower()
    if re.search(r"\bkgs?\b|per kilo", text):
        return "kg"
    if re.search(r"\bcbm\b|\bw/?m\b|\bm3\b", text):
        return "cbm"
    if re.search(r"\bb/?l\b|\bawb\b|\bshipment\b|\bper set\b|\bper doc", text) and not re.search(
        r"cntr|container|box|teu", text
    ):
        return "shipment"
    if re.search(r"cntr|container|\bbox\b|\bunit\b", text):
        return "container"
    return "shipment" if charge_key(label)[0] in _PER_SHIPMENT else fallback


def _column(header: str, currency: Optional[str]) -> Optional[dict[str, Any]]:
    """What the figures below this heading are, or None."""
    if not header or len(header) > 60:
        return None
    bare = re.sub(r"\((?:[^()]*)\)", " ", header)
    plain = " ".join(re.sub(r"[^a-z0-9+]+", " ", bare.lower()).split())
    for name, pattern in _COLUMNS:
        if pattern.match(plain):
            return {"is": name}
    money = currency_in(header) or currency
    if re.fullmatch(r"min(?:imum)?(?: charge)?|m", plain):
        return {"is": "minimum", "currency": money}
    if (
        re.fullmatch(r"n|normal|(?:up to |<|- ?)?45(?: ?kgs?)?|under 45", re.sub(r"\s+", " ", bare.lower().strip()))
        and "+" not in bare
    ):
        return {"is": "break", "from": 0, "currency": money}
    m = _BREAK.match(bare.strip())
    if (
        m
        and (bare.strip()[0] in "+>" or m[2] or m[3])
        and int(m[1]) in (45, 50, 100, 200, 250, 300, 500, 1000, 2000, 3000, 5000)
    ):
        return {"is": "break", "from": int(m[1]), "currency": money}
    size = box(bare) if re.search(r"(?<!\d)(?:20|40|45)(?!\d)", bare) and len(plain) <= 30 else None
    rest = re.sub(
        r"\b(?:20|40|45)\s*(?:ft|gp|dv|dc|hc|hq|rf|rh|std|st|high cube)?\b|\b(?:usd|eur|per|container|cntr|box|dry)\b",
        " ",
        plain,
    )
    label = " ".join(re.sub(r"\((?:[^()]*)\)|\b(?:USD|EUR|GBP|AED|SAR|CNY)\b|[$€£]", " ", header).split())
    if size and not known_charge(rest):
        return {"is": "price", "size": size, "currency": money}
    if known_charge(plain) and charge_key(plain)[0] != "freight":
        return {
            "is": "charge",
            "label": re.sub(
                r"\s*\b(?:20|40|45)\s*'?\s*(?:ft|gp|dv|dc|hc|hq|rf)?\b",
                "",
                re.sub(r"\s*(?:/|per)\s*(?:b/?l|awb|kgs?|cbm|cntr|container|box|shipment)\b.*$", "", label, flags=re.I),
                flags=re.I,
            ).strip()
            or label,
            "size": size,
            "header": header,
            "currency": money,
        }
    if re.search(r"\bcbm\b|\bw m\b|\blcl\b", plain):
        return {"is": "price", "unit": "cbm", "currency": money}
    if re.search(r"\bkgs?\b", plain):
        return {"is": "price", "unit": "kg", "currency": money}
    if _BASE.search(plain):
        return {"is": "price", "currency": money}
    return None  # fmt: skip


# A box heading that is clear whatever happened to the marks in it: "20° GP".
_PLAIN_BOX = re.compile(r"^\W*(?:20|40|45)\W*(?:gp|dv|dc|st|std|hc|hq|rf|rh|ot|fr|ft)\W*$", re.I)


def _header(row: list[Any], currency: Optional[str]) -> Optional[dict[int, dict[str, Any]]]:
    """The row that names the columns: where from, where to and at least one price."""
    cells = [_text(c) for c in row]
    if sum(bool(c) for c in cells) < 3 or any(isinstance(c, int | float) and c > 100 for c in row):
        return None
    columns: dict[int, dict[str, Any]] = {}
    for i, text in enumerate(cells):
        if found := _column(text, currency):
            once = found["is"] in {name for name, _ in _COLUMNS}
            if once and any(c["is"] == found["is"] for c in columns.values()):
                continue
            if isinstance(row[i], pdf_tables.Unsure) and found["is"] == "price" and not _PLAIN_BOX.match(text):
                found = found | {"misread": text[:30]}
            columns[i] = found
    kinds = {c["is"] for c in columns.values()}
    return columns if {"origin", "destination"} <= kinds and kinds & {"price", "break", "minimum"} else None


_LIST_NAME = re.compile(
    r"^(?:(?:local |additional )?(?:sur)?charges?(?: name| type| description)?|description|item|fee)$", re.I
)
_LIST_AMOUNT = re.compile(r"\b(?:amount|rate|price|charge|usd|eur|aed|sar|cost)\b", re.I)


def _list_header(row: list[Any]) -> Optional[dict[str, int]]:
    """A table of charges that hold for every lane: name, amount, and what it is counted per."""
    cells = [_text(c) for c in row]
    name = next((i for i, c in enumerate(cells) if _LIST_NAME.match(c)), None)
    if name is None:
        return None
    where = {"name": name}
    for i, text in enumerate(cells):
        if i == name or not text:
            continue
        if re.match(r"^(?:per|unit|basis|uom)\b", text, re.I):
            where.setdefault("per", i)
        elif re.match(r"^(?:currency|curr?|ccy)$", text, re.I):
            where.setdefault("currency", i)
        elif _LIST_AMOUNT.search(text):
            where.setdefault("amount", i)
    return where if "amount" in where else None


# --- Putting it together --------------------------------------------------------------------------


def _validity(text: str) -> tuple[Optional[date], Optional[date]]:
    """ "Valid from 1 Jan 2027 to 31 Mar 2027" or "Validity: until 31/03/2027"."""
    if not re.search(r"valid|effective|expir", text, re.I):
        return None, None
    found = [day for _, day, _ in rules.dates(text)][:2]
    if len(found) == 2:
        return min(found), max(found)
    if len(found) == 1:
        starts = re.search(r"\b(?:from|effective|as of|starting)\b", text, re.I) and not re.search(
            r"\b(?:until|till|to|expir\w*)\b", text, re.I
        )
        return (found[0], None) if starts else (None, found[0])
    return None, None  # fmt: skip


def _mode(tab: str, units: set[str], text: str) -> Optional[str]:
    about = f"{tab} {text}".lower()
    if units & {"break"} or re.search(r"\bair\b|\bairfreight\b", about):
        return "air"
    if units & {"container", "cbm"} or re.search(r"\bsea\b|\bocean\b|\bfcl\b|\blcl\b", about):
        return "sea"
    return "road" if re.search(r"\broad\b|\btruck", about) else None


def read(data: bytes, filename: str) -> Reading:
    reading = Reading()
    table, grids = _Table(), _grids(data, filename, reading)
    for tab, grid in grids:
        table = _read_tab(reading, tab, grid, table if reading.paged else _Table())
    if not reading.rows and reading.paged:
        for tab, grid in grids:
            _without_headings(reading, tab, grid)
    if not reading.rows and reading.paged:
        # The rates are on there for a person to see. They can type them in beside the page.
        reading.notes.append("We found no table with an origin, a destination and a price. Add the rates by hand.")
    elif not reading.rows:
        raise Unreadable(
            "We found no rates in that file. It needs a row of headings with the origin, the destination and at least one price."
        )
    if len(reading.rows) > MAX_LANES:
        raise Unreadable(f"That file has more than {MAX_LANES:,} rates. Split it by region and upload the parts.")
    for row in [*reading.rows, *reading.general]:
        row["currency"] = row["currency"] or reading.currency
    reading.notes = list(dict.fromkeys(reading.notes))[:40]
    return reading


def _without_headings(reading: Reading, tab: str, grid: list[list[Any]]) -> None:
    """The headings could not be read, but a line with two places and a figure is most likely a rate. Every one of
    them is for a person to complete: only they can see which container the figure is for."""
    for at, raw in enumerate(grid, 1):
        cells = [_text(c) for c in raw]
        ends = [c for c in cells if (p := rules.place(c)) and p.known and not re.search(r"\d", c)][:2]
        figures = [(i, amount(c)) for i, c in enumerate(cells) if (amount(c) or 0) >= 100]
        if len(ends) < 2 or not figures:
            continue
        for i, value in figures[:6]:
            charge = {
                "label": "Freight",
                "amount": value,
                "per": "container",
                "size": None,
                "cell": reading.where(at, i),
            }
            reading.rows.append(
                {
                    "tab": tab, "row": at, "currency": reading.currency, "transit_days": None, "free_days": None, "valid_from": None,
                    "valid_until": None, "carrier": None, "remarks": None, "unit": "container", "equipment": None, "breaks": [],
                    "minimum": None, "charges": [charge], "mode": "sea", "origin": city(ends[0]), "destination": city(ends[1]),
                    "check": "We could not read the headings of this table. Say which container this price is for",
                }
            )  # fmt: skip


def _read_tab(reading: Reading, tab: str, grid: list[list[Any]], table: _Table) -> _Table:
    columns, listing, tab_currency = table.columns, table.listing, table.currency
    last: dict[str, str] = {}
    near: dict[str, str] = {}  # the ends named last, a fair guess for a cell that says nothing
    before = f"{table.before} {' '.join(_text(c) for row in grid[:12] for c in row)}"[:2000]

    for at, raw in enumerate(grid, 1):
        filled = [(i, c) for i, c in enumerate(raw) if _text(c)]
        if not filled:
            listing = listing if reading.paged else None
            continue
        if reading.paged:
            last = {}  # an empty cell does not say what it was merged with
        if header := _header(raw, tab_currency):
            columns, listing, last = header, None, {}
            unused = [_text(c) for i, c in filled if i not in header]
            if unused:
                names = ", ".join(f'"{u[:40]}"' for u in unused[:8])
                reading.skipped.append({"tab": tab, "row": at, "why": f"Columns not used: {names}"})
                if reading.scanned:  # perhaps a price column whose heading was misread
                    columns = columns | {
                        i: {"is": "unknown", "label": _text(c)[:30]} for i, c in filled if i not in header
                    }
            continue
        if found := _list_header(raw):
            listing, columns = found, None
            continue
        if len(filled) <= 2 and not (listing and len(filled) == 2 and amount(filled[1][1]) is not None):
            text = " ".join(_text(c) for _, c in filled)
            if len(filled) == 1 or not columns or amount(filled[1][1]) is None:
                _small_print(reading, text)
                tab_currency = tab_currency or (
                    currency_in(text) if re.search(r"\b(?:rate|price|currenc|all)", text, re.I) else None
                )
                reading.currency = reading.currency or tab_currency
                continue
        if listing:
            _general(reading, tab, at, raw, listing, tab_currency)
        elif columns:
            _lane(reading, tab, at, raw, columns, last, near, tab_currency, before)
            near |= last
    return _Table(columns, listing, tab_currency, before)


def _small_print(reading: Reading, text: str) -> None:
    start, end = _validity(text)
    reading.valid_from = reading.valid_from or start
    reading.valid_until = reading.valid_until or end
    if len(text) > 12 and re.search(r"[a-z]{3}", text, re.I):
        reading.notes.append(text[:300])


def _general(
    reading: Reading, tab: str, at: int, raw: list[Any], where: dict[str, int], currency: Optional[str]
) -> None:
    def cell(name: str) -> Any:
        return raw[where[name]] if name in where and where[name] < len(raw) else None

    label, value = _text(cell("name")), amount(cell("amount"))
    if not label:
        return
    written, check = _text(cell("amount")), None
    if value is None:
        if _NOTHING.match(written) or _INCLUDED.match(written):
            return
        if not re.search(r"\d", written) and not _unread(cell("amount")):
            reading.skipped.append({"tab": tab, "row": at, "why": f'{label[:60]}: "{written[:60]}" is not an amount'})
            return
        check = f'"{written[:60]}" is not one amount'
    elif not value:
        return
    elif isinstance(cell("amount"), pdf_tables.Unsure):
        check = f'"{written[:60]}" is hard to read'
    money = currency_in(_text(cell("currency"))) or currency_in(_text(cell("amount"))) or currency
    per = _per(f"{_text(cell('per'))} {label}", label, "container")
    size = box(label) if re.search(r"(?<!\d)(?:20|40|45)(?!\d)", label) else None
    charge = {
        "label": label[:200],
        "amount": value,
        "per": per,
        "size": size,
        "cell": reading.where(at, where["amount"]),
    }
    reading.general.append({"tab": tab, "row": at, "currency": money, "charges": [charge], "check": check})


def _for_box(charge: dict[str, Any], equipment: Optional[str], columns: dict[int, dict[str, Any]]) -> bool:
    """A surcharge headed "BAF 40" also holds for a 40HC, unless the sheet has a separate one for that."""
    size = charge["size"]
    if size is None or size == equipment:
        return True
    if not equipment or not equipment.startswith(size):
        return False
    key = charge_key(charge["label"])
    same = [c for c in columns.values() if c["is"] == "charge" and c["size"] == equipment]
    return all(charge_key(c["label"]) != key for c in same)


def _lane(
    reading: Reading,
    tab: str,
    at: int,
    raw: list[Any],
    columns: dict[int, dict[str, Any]],
    last: dict[str, str],
    near: dict[str, str],
    currency: Optional[str],
    before: str,
) -> None:
    def cell(name: str) -> Any:
        i = next((i for i, c in columns.items() if c["is"] == name), None)
        return raw[i] if i is not None and i < len(raw) else None

    for end in ("origin", "destination"):  # merged cells say it once, for the rows below too
        if text := _text(cell(end)):
            last[end] = text
    figures = [
        (i, c, raw[i])
        for i, c in columns.items()
        if c["is"] in ("price", "break", "minimum", "charge") and i < len(raw)
    ]
    unclear_prices: dict[int, str] = {}
    sizes = [(c.get("size"), c.get("unit")) for c in columns.values() if c["is"] == "price"]
    for n, (i, c, v) in enumerate(figures):
        written = _text(v)
        if c["is"] == "price" and c.get("unit") is None and isinstance(v, str) and (two := _TWO_WAYS.search(written)):
            # "1.850" is 1,850 to a German and 1.85 to an American. For a box we expect the first, and ask.
            unclear_prices[i] = f'"{written[:40]}" can be read in two ways'
            figures[n] = (i, c, float(two[0].replace(".", "")))
        elif c["is"] in ("price", "break") and amount(v) is None and _unread(v):
            unclear_prices[i] = "Something stands there that we could not read"
        elif c["is"] in ("price", "break") and amount(v) is None and re.search(r"\d", written):
            unclear_prices[i] = f'"{written[:40]}" is not one price'
        elif c["is"] in ("charge", "minimum") and amount(v) is None and _unread(v):
            unclear_prices[i] = "something stands there that we could not read"
        elif amount(v) is not None and isinstance(v, pdf_tables.Unsure):
            unclear_prices[i] = f'"{written[:40]}" is hard to read'
        if reading.scanned and amount(figures[n][2]) is not None and i not in unclear_prices:
            twice = c["is"] == "price" and sizes.count((c.get("size"), c.get("unit"))) > 1
            if "misread" in c or twice:
                heading = c.get("misread") or c.get("size") or ""
                unclear_prices[i] = f'The heading above it is hard to read ("{heading}")'
    has_price = any(
        amount(v) is not None or i in unclear_prices for i, c, v in figures if c["is"] in ("price", "break")
    )
    if not has_price:
        words = [_text(v) for _, c, v in figures if c["is"] == "price" and _text(v)]
        if words and not all(_NOTHING.match(w) for w in words):
            reading.skipped.append({"tab": tab, "row": at, "why": f'"{words[0][:60]}" is not a price'})
        elif not words and len([c for c in raw if _text(c)]) <= 3:
            _small_print(reading, " ".join(_text(c) for c in raw if _text(c)))
        return
    doubts: list[str] = []
    if not last.get("origin") or not last.get("destination"):
        empty = [end for end in ("origin", "destination") if not last.get(end)]
        doubts.append(f"The {' and '.join(empty)} is not in this row. It may belong to the row above or below")
        last = {**{end: near.get(end, "") for end in empty}, **last}
    if reading.scanned:
        for i, c in columns.items():
            harmless = re.search(r"\bdays?\b|\btime\b|\bdate\b", c.get("label", ""), re.I)
            if c["is"] == "unknown" and not harmless and i < len(raw) and amount(raw[i]):
                doubts.append(
                    f'We do not know what "{_text(raw[i])[:20]}" is, because we could not read its heading ("{c["label"]}")'
                )
        for end in ("origin", "destination"):
            known = [rules.place(p) for p in re.split(r"[/;]", last[end]) if p.strip()]
            if last[end] and (isinstance(cell(end), pdf_tables.Unsure) or not all(k and k.known for k in known)):
                doubts.append(f'"{last[end][:40]}" may be misspelt')

    money = (
        currency_in(_text(cell("currency")))
        or next((c["currency"] for _, c, _ in figures if c.get("currency")), None)
        or currency
    )
    stated = _text(cell("equipment"))
    shared = {
        "tab": tab, "row": at, "currency": money, "transit_days": _days(cell("transit")), "free_days": _days(cell("free")),
        "valid_from": iso(_day(cell("valid_from"))), "valid_until": iso(_day(cell("valid_until"))),
        "carrier": _text(cell("carrier"))[:255] or None, "remarks": _text(cell("remarks"))[:300] or None,
    }  # fmt: skip
    unclear = [
        f"{c['label']}: {_text(v)[:60]}"
        for _, c, v in figures
        if c["is"] == "charge" and amount(v) is None and not _NOTHING.match(_text(v)) and not _INCLUDED.match(_text(v))
    ]
    if unclear:
        shared["remarks"] = "; ".join(filter(None, [shared["remarks"], *unclear]))
    included = [c["label"] for _, c, v in figures if c["is"] == "charge" and _INCLUDED.match(_text(v))]
    if included:
        shared["remarks"] = "; ".join(filter(None, [shared["remarks"], f"Included: {', '.join(included)}"]))

    offers: list[dict[str, Any]] = []
    breaks = [
        {"from": c["from"], "amount": amount(v), "cell": reading.where(at, i)}
        for i, c, v in figures
        if c["is"] == "break" and amount(v)
    ]
    unclear_breaks = [
        unclear_prices[i] for i, c, _ in figures if c["is"] in ("break", "minimum") and i in unclear_prices
    ]
    unclear_charges = {i: unclear_prices[i] for i, c, _ in figures if c["is"] == "charge" and i in unclear_prices}
    if breaks:
        minimum = next(
            ((amount(v), reading.where(at, i)) for i, c, v in figures if c["is"] == "minimum" and amount(v)), None
        )
        offers.append(
            {
                "unit": "kg",
                "equipment": None,
                "breaks": sorted(breaks, key=lambda b: b["from"]),
                "minimum": minimum and minimum[0],
                "charges": [],
                "doubts": unclear_breaks,
            }
        )
    for i, c, v in figures:
        if c["is"] != "price" or not (amount(v) or i in unclear_prices):
            continue
        size = c.get("size") or (box(stated) if stated else None)
        unit = c.get("unit") or (
            "container"
            if size
            else "cbm"
            if re.search(r"\blcl\b", f"{stated} {tab}", re.I)
            else "kg"
            if re.search(r"\bkg\b", stated, re.I)
            else "container"
            if re.search(r"\bfcl\b", tab, re.I)
            else "shipment"
        )
        minimum = next((amount(x) for _, d, x in figures if d["is"] == "minimum" and amount(x)), None)
        base = {"label": "Freight", "amount": amount(v), "per": unit, "size": size, "cell": reading.where(at, i)}
        doubt = [unclear_prices[i]] if i in unclear_prices else []
        offers.append(
            {"unit": unit, "equipment": size, "breaks": [], "minimum": minimum, "charges": [base], "doubts": doubt}
        )
    mode = _mode(tab, {"break"} if breaks else {o["unit"] for o in offers}, before)
    for offer in offers:
        why = [*doubts, *offer.pop("doubts")]
        for i, c, v in figures:
            if c["is"] != "charge" or not _for_box(c, offer["equipment"], columns):
                continue
            if not amount(v) and i not in unclear_charges:
                continue
            why += [f"{c['label']}: {unclear_charges[i]}"] if i in unclear_charges else []
            per = _per(c["header"], c["label"], offer["unit"])
            offer["charges"].append(
                {"label": c["label"][:200], "amount": amount(v), "per": per, "size": None, "cell": reading.where(at, i)}
            )
        shared["check"] = ". ".join(why) or None
        for origin in _places(last["origin"]) or [""]:
            for destination in _places(last["destination"]) or [""]:
                reading.rows.append({**shared, **offer, "mode": mode, "origin": origin, "destination": destination})
    # fmt: skip


def iso(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value else None
