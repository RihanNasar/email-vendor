"""The Excel sheet a team keeps its jobs in: read it as it is, and hand one back that can be read again.

Nobody has to change their sheet. The headings are recognised, a person can correct that, and the answer is remembered.
Nothing is saved before somebody has seen what would change.

The same sheet comes back every week, and in between the shipping lines move dates here. So a cell only counts when a
person changed it: compared with what the sheet said last time, or, in a sheet that was downloaded here, with what was in
it then. An old date in an old file therefore never undoes a newer one. An empty cell never empties anything.
"""

import io
import re
import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, undefer

from app.ai import documents, rules
from app.core.db import utcnow
from app.domain import channels, settings_store
from app.domain import schemas as s
from app.domain.events import Actor, record
from app.domain.models import Customer, File, Partner, Shipment, User
from app.services import customers, rate_reader, shipments

MAX_JOBS = 3000
MAX_SECONDS = 20
SHOWN = 300
SNAPSHOT = "_purser"  # a hidden tab in our own download: what each cell said

# field -> (heading in our download, other names people give it)
FIELDS: dict[str, tuple[str, str]] = {
    "ref": ("Purser no.", "purser purserno purserref purserreference"),
    "external_ref": (
        "Job no.",
        "job jobno jobnumber jobref jobid file fileno filenumber fileref ourref ourreference reference referenceno refno ref "
        "shipmentno shipmentid shipmentnumber shipment srno enquiryno",
    ),
    "customer": ("Customer", "customer customername client clientname account accountname shippername buyer party"),
    "customer_email": ("Customer email", "email emailid customeremail clientemail contactemail mail"),
    "customer_ref": (
        "Customer ref.",
        "customerref customerreference po pono ponumber clientref clientreference orderno",
    ),
    "vendor": (
        "Vendor",
        "vendor vendorname agent agentname supplier transporter haulier trucker subcontractor bookedwith forwarder coloader",
    ),
    "status": ("Status", "status shipmentstatus jobstatus currentstatus stage state"),
    "mode": ("Mode", "mode modeoftransport transportmode freightmode shipmentmode airsea type shipmenttype"),
    "route": ("Route", "route lane sector routing polpod origindestination fromto"),
    "origin": ("From", "from origin pol portofloading loadingport loadport placeofloading departureport aol pickup"),
    "destination": (
        "To",
        "to destination pod portofdischarge dischargeport dischargingport finaldestination fpod aod delivery deliveryplace",
    ),
    "container_no": (
        "Container",
        "container containers containerno containernos containernumber cntr cntrno cntrnumber box",
    ),
    "bl_no": (
        "B/L or AWB",
        "bl blno blnumber billoflading mbl mblno mbl/hbl awb awbno mawb mawbno blawb blorawb blawbno",
    ),
    "booking_no": ("Booking", "booking bookingno bookingnumber bookingref bkg bkgno"),
    "carrier": ("Carrier", "carrier line shippingline linername liner airline sline"),
    "vessel": (
        "Vessel, flight or truck",
        "vessel vesselname vesselvoyage voyage flight flightno truck truckno vesselflightortruck",
    ),
    "etd": ("Departure", "etd departure departuredate sailingdate saileddate atd sob dateofdeparture"),
    "eta": ("Arrival", "eta arrival arrivaldate etadate ata expectedarrival"),
    "delivered_on": ("Delivered on", "delivered deliveredon deliverydate dateofdelivery deliveredate poddate"),
    "free_days": ("Free days", "freedays freetime detentionfreedays freetimedays"),
    "commodity": ("Goods", "goods commodity cargo description cargodescription product item goodsdescription"),
    "packages": ("Packages", "packages pkgs noofpackages pieces pcs cartons qty quantity ctns pallets"),
    "weight_kg": (
        "Weight, kg",
        "weight weightkg grossweight gw gwkgs grossweightkg gwt kgs kg weightkgs chargeableweight",
    ),
    "volume_cbm": ("Volume, cbm", "volume volumecbm cbm m3 measurement"),
    "equipment": ("Equipment", "equipment containertype containersize size cntrtype loadtype containersizetype"),
    "incoterm": ("Incoterm", "incoterm incoterms terms deliveryterms"),
    "shipper": ("Shipper", "shipper exporter consignor sender"),
    "consignee": ("Consignee", "consignee importer receiver"),
    "currency": ("Currency", "currency curr ccy"),
    "cost_total": (
        "Cost",
        "cost buying buyrate buy buyingrate costprice totalcost purchase agreedcost vendorcost freightcost",
    ),
    "sell_total": (
        "Price",
        "price selling sellrate sell sellingrate sellingprice totalsell revenue sale sales quoted amount",
    ),
}
_TITLES = {
    name: f
    for f, (label, others) in FIELDS.items()
    for name in [re.sub(r"[^a-z0-9]", "", label.lower()), *others.split()]
}
IDENTITY = ("ref", "external_ref", "bl_no", "booking_no", "container_no", "customer_ref")
_DATES = ("etd", "eta", "delivered_on")
_AMOUNTS = ("weight_kg", "volume_cbm", "cost_total", "sell_total")
_COLUMNS = (
    "ref",
    "customer",
    "customer_email",
    "vendor",
    "delivered_on",
    "route",
    "currency",
    "cost_total",
    "sell_total",
)
_STATUS = [  # first match wins
    ("cancelled", r"cancel"),
    ("delivered", r"deliver(?!y (?:planned|pending|order))|\bpod\b|complet|closed|done|finish"),
    ("customs", r"custom|clear"),
    ("arrived", r"arriv|at port|discharg|landed|berth"),
    ("in_transit", r"transit|sail|board|depart|on ?the ?way|en ?route|shipped|loaded|flown|moving|enroute"),
    ("booked", r"book|confirm"),
    ("planned", r"plan|pending|open|new|await|quot|hold|to be"),
]
_MODE = [
    ("air", r"\bair|awb|flight"),
    ("rail", r"rail|train"),
    ("road", r"road|land|truck|ftl|ltl"),
    ("sea", r"sea|ocean|fcl|lcl|vessel"),
]


@dataclass
class Job:
    """One job: often several rows, one for each container."""

    rows: list[int]
    values: dict[str, Any]
    unclear: list[str] = field(default_factory=list)


@dataclass
class Plan:
    job: Job
    action: str  # new|changed|same|skipped
    shipment: Optional[Shipment] = None
    changes: dict[str, Any] = field(default_factory=dict)
    says: list[str] = field(default_factory=list)  # what will change, for a person to read
    notes: list[str] = field(default_factory=list)
    why: Optional[str] = None


# --- The file -----------------------------------------------------------------------------------


def _title(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def _open(file: File) -> tuple[list[tuple[str, list[list[Any]]]], dict[str, dict[str, str]]]:
    """(the tabs, what our own download said in each cell)."""
    kind = documents._kind(file.data or b"", file.filename)
    if kind not in ("excel", "csv"):
        old = file.filename.lower().endswith(".xls")
        raise HTTPException(
            400,
            "This is the old Excel format. Open it, save it as .xlsx and choose that."
            if old
            else "Choose an Excel (.xlsx) or CSV file.",
        )
    try:
        tabs = rate_reader._grids(file.data, file.filename, rate_reader.Reading())
    except rate_reader.Unreadable as exc:
        raise HTTPException(400, str(exc)) from None
    tabs = [(name, grid) for name, grid in tabs if any(any(c not in (None, "") for c in row) for row in grid)]
    if not tabs:
        raise HTTPException(400, "That file is empty")
    return tabs, _snapshot(file.data) if kind == "excel" else {}


def _snapshot(data: bytes) -> dict[str, dict[str, str]]:
    import openpyxl

    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            if SNAPSHOT not in book.sheetnames:
                return {}
            said: dict[str, dict[str, str]] = defaultdict(dict)
            for ref, name, value in book[SNAPSHOT].iter_rows(max_col=3, max_row=200_000, values_only=True):
                if ref and name in FIELDS:
                    said[str(ref)][name] = str(value or "")
            return dict(said)
        finally:
            book.close()
    except Exception:  # then it is an ordinary sheet
        return {}


def _heading(grid: Sequence[Sequence[Any]], known: dict[str, str]) -> Optional[int]:
    """The row with the headings: the one that says the most."""
    best, score = None, 1
    for i, row in enumerate(grid[:30]):
        found = {f for c in row if (f := known.get(_title(c)) or _TITLES.get(_title(c)))}
        if len(found) > score:
            best, score = i, len(found)
    return best


def _day_first(cells: Iterable[Any]) -> tuple[bool, bool]:
    """(is 05/02 the 5th of February, are we sure)."""
    first = second = both = 0
    for cell in cells:
        if isinstance(cell, str) and (m := re.match(r"\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}\b", cell)):
            a, b = int(m[1]), int(m[2])
            first, second = first + (a > 12), second + (b > 12)
            both += a <= 12 and b <= 12 and a != b
    if second and not first:
        return False, True
    return True, bool(first and not second) or not both


def _letter(index: int) -> str:
    return re.sub(r"\d", "", rate_reader.cell_name(1, index))


@dataclass
class Sheet:
    tabs: list[str]
    tab: str
    head: int  # index of the heading row
    grid: list[list[Any]]
    columns: dict[int, str]  # column -> field
    day_first: bool
    dates_sure: bool
    said: dict[str, dict[str, str]]


def _known(db: Session) -> dict[str, str]:
    return settings_store.get(db, "job_sheet_columns") or {}


def look(db: Session, file: File, choice: Optional[s.JobSheetChoice] = None) -> Sheet:
    choice = choice or s.JobSheetChoice()
    tabs, said = _open(file)
    known = _known(db)
    heads = {name: _heading(grid, known) for name, grid in tabs}
    tab = choice.tab or next((name for name, _ in tabs if heads[name] is not None), None)
    grid = next((g for name, g in tabs if name == tab), None)
    if grid is None or heads.get(tab or "") is None:
        raise HTTPException(
            400,
            "There is no row with headings we know, such as Job no., Customer, From, To, ETA. Add one above the jobs and try "
            "again.",
        )
    head = heads[tab]
    if choice.columns is not None:
        columns = {int(i): f for i, f in choice.columns.items() if f in FIELDS and int(i) < rate_reader.MAX_COLS}
        if len(set(columns.values())) < len(columns):
            raise HTTPException(400, "Two columns are set to the same thing. Choose one of them.")
    else:
        columns = {}
        for i, cell in enumerate(grid[head]):
            name = known.get(_title(cell), _TITLES.get(_title(cell)))
            if name and name in FIELDS and name not in columns.values():  # the first of two alike wins
                columns[i] = name
    dated = [i for i, f in columns.items() if f in _DATES]
    guess, sure = _day_first(row[i] for row in grid[head + 1 :] for i in dated if i < len(row))
    day_first = guess if choice.day_first is None else choice.day_first
    return Sheet([n for n, _ in tabs], tab, head, grid, columns, day_first, sure or choice.day_first is not None, said)


# --- What a cell says -----------------------------------------------------------------------------


def _day(cell: Any, day_first: bool) -> Optional[date]:
    if isinstance(cell, datetime):
        return cell.date()
    if isinstance(cell, date):
        return cell
    text = str(cell).strip()
    if isinstance(cell, int | float) or re.fullmatch(r"\d{5}(?:\.\d+)?", text):  # Excel's own count of days
        days = float(text)
        return date(1899, 12, 30) + timedelta(days=int(days)) if 30_000 < days < 80_000 else None
    if m := re.match(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](20\d\d|\d\d)\b", text):
        a, b, year = int(m[1]), int(m[2]), int(m[3])
        day, month = (a, b) if day_first else (b, a)
        if month > 12:
            day, month = month, day
        return rules._build(year, month, day)
    hit = rules.parse_date(text)
    return hit.value if hit else None


def _number(cell: Any) -> Optional[float]:
    if isinstance(cell, bool):
        return None
    if isinstance(cell, int | float):
        return round(float(cell), 3)
    m = re.search(r"\d[\d.,\s']*", str(cell))
    return rules.parse_number(m[0]) if m else None


def _first(rows: list[tuple[str, str]], text: str) -> Optional[str]:
    return next((name for name, pattern in rows if re.search(pattern, text, re.I)), None)


def _text(cell: Any) -> str:
    if isinstance(cell, float) and cell.is_integer():
        cell = int(cell)  # Excel keeps every number as a fraction, also a job number
    return " ".join(str(cell).replace("\x00", "").split())


def _read_cell(name: str, cell: Any, day_first: bool, job: Job) -> None:
    text = _text(cell)
    if not text or text.lower() in ("-", "--", "n/a", "na", "nil", "tba", "tbc", "tbd", "none", "x", "?"):
        return
    label, value = FIELDS[name][0], None
    if name in _DATES:
        value = _day(cell, day_first)
    elif name in _AMOUNTS:
        value = _number(cell)
        if name in ("cost_total", "sell_total") and (money := rules.find_money(text)):
            value = money[0].amount
            job.values.setdefault("currency", money[0].currency)
        if name == "weight_kg" and value and re.search(r"\d\s*(?:mt|tons?|tonnes?)\b", text, re.I):
            value *= 1000
    elif name == "free_days":
        number = _number(cell)
        value = int(number) if number is not None and 0 <= number <= 365 else None
    elif name == "status":
        value = _first(_STATUS, text)
    elif name == "mode":
        value = _first(_MODE, text)
    elif name == "currency":
        value = rules.parse_currency(text)
    elif name == "customer_email":
        found = re.search(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", text)
        value = found[0].lower() if found else None
    elif name == "ref":
        found = re.search(r"\bS-\d{3,10}\b", text.upper())
        value = found[0] if found else None
    elif name == "container_no":
        value = shipments.normalise_containers(text)
    elif name == "route":
        parts = [p.strip() for p in re.split(r"\s+(?:to|[-–>/]+|→)\s+|\s*(?:→|->|>)\s*", text, flags=re.I) if p.strip()]
        if len(parts) >= 2:
            job.values.setdefault("origin", parts[0][:255])
            job.values.setdefault("destination", parts[-1][:255])
            return
    else:
        limit = getattr(Shipment.__table__.columns.get(name), "type", None)
        value = text[: getattr(limit, "length", None) or 1000]
    if value is None:
        job.unclear.append(f"{label}: “{text[:40]}” is not clear")
    elif name == "container_no" and job.values.get(name):
        job.values[name] = shipments.normalise_containers(f"{job.values[name]}, {value}")
    else:
        job.values.setdefault(name, value)


def _key(values: dict[str, Any]) -> Optional[tuple[str, str]]:
    return next(((f, shipments._code(str(values[f]))) for f in IDENTITY if values.get(f)), None)


def read_jobs(sheet: Sheet) -> list[Job]:
    jobs: dict[tuple, Job] = {}
    for n, row in enumerate(sheet.grid[sheet.head + 1 :], sheet.head + 2):
        if not any(c not in (None, "") for c in row):
            continue
        job = Job([n], {})
        for i, name in sheet.columns.items():
            if i < len(row) and row[i] is not None:
                _read_cell(name, row[i], sheet.day_first, job)
        if not job.values:
            continue
        key = _key(job.values) or ("row", str(n))
        if key not in jobs:
            jobs[key] = job
            if len(jobs) > MAX_JOBS:
                raise HTTPException(400, f"That sheet has more than {MAX_JOBS:,} jobs. Leave out the finished ones.")
            continue
        same = jobs[key]  # another container of the same job
        same.rows.append(n)
        boxes = [x for x in (same.values.get("container_no"), job.values.get("container_no")) if x]
        same.values = {**job.values, **same.values}
        if boxes:
            same.values["container_no"] = shipments.normalise_containers(", ".join(boxes))
        same.unclear += job.unclear
    return list(jobs.values())


# --- What would change ----------------------------------------------------------------------------


def _said(value: Any) -> str:
    """One way to write a value down, to see whether a cell changed."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.10g}"
    return str(value if value is not None else "")


def _now(shipment: Shipment, name: str) -> Any:
    """What we have in that place."""
    if name == "customer":
        return shipment.customer.name if shipment.customer else shipment.contact_name
    if name == "customer_email":
        address = shipment.contact_email or (shipment.customer.email if shipment.customer else None)
        return None if channels.number_in(address) else address
    if name == "vendor":
        return shipment.partner.company if shipment.partner else None
    if name == "delivered_on":
        return shipment.delivered_at.date() if shipment.delivered_at else None
    return getattr(shipment, name)


def _alike(a: Any, b: Any) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return " ".join(a.lower().split()) == " ".join(b.lower().split())
    if isinstance(a, int | float) and isinstance(b, int | float):
        return abs(a - b) < 0.005
    return a == b


class _Files:
    """Everything on file that a row can point at, looked up once for the whole sheet."""

    def __init__(self, db: Session):
        self.by: dict[str, dict[str, set[int]]] = {name: defaultdict(set) for name in IDENTITY}
        columns = [getattr(Shipment, name) for name in IDENTITY]
        closed = {}
        for row_id, status, *values in db.execute(select(Shipment.id, Shipment.status, *columns)):
            closed[row_id] = status in shipments.CLOSED
            for name, value in zip(IDENTITY, values, strict=True):
                for part in str(value or "").split(",") if name == "container_no" else [str(value or "")]:
                    if code := shipments._code(part):
                        self.by[name][code].add(row_id)
        self.closed = closed
        self.vendors = {self.plain(c): i for i, c in db.execute(select(Partner.id, Partner.company))}
        self.customers = {self.plain(n): i for i, n in db.execute(select(Customer.id, Customer.name))}

    @staticmethod
    def plain(name: str) -> str:
        from app.services.links import _without_suffix

        return re.sub(r"[^\w]", "", _without_suffix(name).lower())

    def find(self, values: dict[str, Any]) -> tuple[Optional[int], Optional[str]]:
        """(the shipment, why it is not certain). The first number that is known decides."""
        for name in IDENTITY:
            if not values.get(name):
                continue
            codes = [shipments._code(x) for x in str(values[name]).split(",")]
            hits = set().union(*(self.by[name].get(c, set()) for c in codes))
            if name in ("container_no", "customer_ref"):  # boxes and order numbers come back
                hits = {i for i in hits if not self.closed[i]}
            if len(hits) == 1:
                return next(iter(hits)), None
            if hits:
                return None, f"{FIELDS[name][0]} {values[name]} is on {len(hits)} shipments here"
        return None, None


def _changes(shipment: Shipment, values: dict[str, Any], before: dict[str, str]) -> dict[str, Any]:
    changes = {}
    for name, value in values.items():
        if name in ("ref", "route") or _alike(value, now := _now(shipment, name)):
            continue
        if name in before and before[name] == _said(value) and now is not None:
            continue  # nobody touched this cell, and we know better by now
        if name == "status":
            back = shipments.RANK.get(value, 9) < shipments.RANK.get(shipment.status, 9)
            if back and name not in before:
                continue  # the first time we see the sheet, ours is the newer one
        if name == "customer" and shipment.customer and _Files.plain(value) == _Files.plain(shipment.customer.name):
            continue
        if name in ("cost_total", "sell_total", "currency") and shipment.quote_id:
            continue  # what was agreed in the quote stands
        changes[name] = value
    if changes.get("currency") and shipment.currency == changes["currency"]:
        changes.pop("currency")
    return changes


def _show(name: str, value: Any) -> str:
    if name == "status":
        return shipments.STATUS_LABELS[value]
    if isinstance(value, date):
        return shipments.day(value)
    if isinstance(value, float):
        return f"{value:,.10g}"
    return str(value)[:80]


def plan(db: Session, sheet: Sheet) -> list[Plan]:
    if not set(sheet.columns.values()) & set(IDENTITY):
        raise HTTPException(
            400,
            "None of the columns is a job number, B/L, booking or container. Without one we could not find the same job again "
            "next time. Choose which column it is.",
        )
    on_file, plans = _Files(db), []
    found: dict[int, Plan] = {}
    for job in read_jobs(sheet):
        values = job.values
        if not _key(values):
            plans.append(Plan(job, "skipped", why="No job number, B/L, booking or container"))
            continue
        row_id, doubt = on_file.find(values)
        if doubt:
            plans.append(Plan(job, "skipped", why=doubt))
            continue
        one = Plan(job, "new")
        if values.get("etd") and values.get("eta") and values["eta"] < values["etd"] - timedelta(days=1):
            one.notes.append("Arrival is before departure, so both dates are left out")
            values = job.values = {k: v for k, v in values.items() if k not in ("etd", "eta")}
        if "vendor" in values and on_file.plain(values["vendor"]) not in on_file.vendors:
            one.notes.append(f"{values['vendor']} is not one of your vendors, so the vendor is left empty")
        if row_id is None:
            if values.get("ref"):
                one.action, one.why = "skipped", f"There is no shipment {values['ref']} here"
            elif not (values.get("origin") and values.get("destination")):
                one.action, one.why = "skipped", "New here, and it does not say from where to where"
            plans.append(one)
            continue
        if row_id in found:
            one.action, one.why = "skipped", f"The same shipment as row {found[row_id].job.rows[0]}"
            plans.append(one)
            continue
        found[row_id] = one
        plans.append(one)
    rows = {}
    ids = list(found)
    for at in range(0, len(ids), 400):
        query = (
            select(Shipment)
            .where(Shipment.id.in_(ids[at : at + 400]))
            .options(*shipments.LOAD, undefer(Shipment.sheet_said))
        )
        rows |= {x.id: x for x in db.scalars(query).unique()}
    for row_id, one in found.items():
        shipment = one.shipment = rows[row_id]
        before = sheet.said.get(shipment.ref) if one.job.values.get("ref") else None
        one.changes = _changes(shipment, one.job.values, before if before is not None else shipment.sheet_said or {})
        if "vendor" in one.changes and on_file.plain(one.changes["vendor"]) not in on_file.vendors:
            del one.changes["vendor"]
        for name, value in one.changes.items():
            now = _now(shipment, name)
            was = f"{_show(name, now)} → " if now not in (None, "") else ""
            one.says.append(f"{FIELDS[name][0]}: {was}{_show(name, value)}")
        one.action = "changed" if one.changes else "same"
    return plans


def _example(cell: Any) -> str:
    return shipments.day(cell) if isinstance(cell, date) else _text(cell)[:40]


def preview(db: Session, file: File, choice: Optional[s.JobSheetChoice] = None) -> s.JobSheetOut:
    sheet = look(db, file, choice)
    below = sheet.grid[sheet.head + 1 :]
    width = max((len(r) for r in sheet.grid[sheet.head :]), default=0)
    columns = []
    for i in range(min(width, rate_reader.MAX_COLS)):
        head = _text(sheet.grid[sheet.head][i]) if i < len(sheet.grid[sheet.head]) and sheet.grid[sheet.head][i] else ""
        examples = [_example(r[i]) for r in below if i < len(r) and r[i] not in (None, "")][:3]
        if head or examples:
            columns.append(
                s.JobSheetColumn(
                    index=i, letter=_letter(i), title=head[:80], field=sheet.columns.get(i), examples=examples
                )
            )
    problem, plans = None, []
    try:
        plans = plan(db, sheet)
    except HTTPException as exc:  # a person can put it right by choosing the column
        problem = str(exc.detail)
    counts = {a: sum(p.action == a for p in plans) for a in ("new", "changed", "same", "skipped")}
    first = {"skipped": 0, "changed": 1, "new": 2, "same": 3}
    rows = sorted(
        (p for p in plans if p.action != "same" or p.job.unclear), key=lambda p: (first[p.action], p.job.rows[0])
    )
    return s.JobSheetOut(
        file_id=file.id,
        filename=file.filename,
        tabs=sheet.tabs,
        tab=sheet.tab,
        columns=columns,
        fields=[s.JobSheetField(key=k, label=label) for k, (label, _) in FIELDS.items()],
        day_first=sheet.day_first,
        dates_sure=sheet.dates_sure,
        problem=problem,
        **counts,
        rows=[
            s.JobSheetRow(
                row=p.job.rows[0],
                action=p.action,
                ref=p.shipment.ref if p.shipment else None,
                title=_describe(p),
                says=p.says,
                notes=[*([p.why] if p.why else []), *p.notes, *p.job.unclear][:6],
            )
            for p in rows[:SHOWN]
        ],
        more=max(0, len(rows) - SHOWN),
    )


def _describe(one: Plan) -> str:
    values = one.job.values
    number = next((str(values[f]) for f in IDENTITY[1:] if values.get(f)), None) or values.get("ref") or ""
    way = " to ".join(x for x in (values.get("origin"), values.get("destination")) if x)
    if not way and one.shipment:
        way = shipments.route(one.shipment)
    return ", ".join(x for x in (number, values.get("customer"), way) if x)[:200]


# --- Taking it over ------------------------------------------------------------------------------------


def _customer(db: Session, values: dict[str, Any], on_file: _Files, actor: Actor) -> Optional[Customer]:
    name, email = values.get("customer"), values.get("customer_email")
    if name and (row_id := on_file.customers.get(on_file.plain(name))):
        return db.get(Customer, row_id)
    if email and (found := customers.find_by_email(db, email)):
        return found
    if not name:
        return customers.resolve(db, email=email) if email else None
    if email and customers._is_our_own(db, email):
        email = None
    row = customers.create(db, {"name": name[:255], "email": email}, actor)
    on_file.customers[on_file.plain(name)] = row.id
    return row


def _money(db: Session, shipment: Shipment, changes: dict[str, Any], actor: Actor) -> None:
    from app.services import invoices

    said = []
    if currency := changes.pop("currency", None):
        shipment.currency = currency
        said.append(f"Currency set to {currency}")
    for name, label in (("cost_total", "Agreed cost"), ("sell_total", "Price")):
        if name in changes:
            setattr(shipment, name, changes.pop(name))
            if name == "cost_total":
                shipment.cost_lines = []  # one figure for everything
            said.append(f"{label} set to {shipment.currency} {getattr(shipment, name):,.2f}")
    if said:
        record(db, "shipment", shipment.id, "updated", ". ".join(said), actor)
        db.flush()
        for bill in invoices.for_shipment(db, shipment.id):
            if bill.status == "received":
                invoices.audit(db, bill)


def _finish(db: Session, shipment: Shipment, values: dict[str, Any], actor: Actor) -> None:
    status, on = values.pop("status", None), values.pop("delivered_on", None)
    if on and on <= utcnow().date():
        status = "delivered"
    if status and status != shipment.status:
        shipments.update(db, shipment, {"status": status}, actor)
    if on and shipment.status == "delivered":
        shipment.delivered_at = datetime.combine(on, datetime.min.time())
        if step := shipments._milestone(shipment, "delivered"):
            step.done_at = shipment.delivered_at


def _create(db: Session, one: Plan, on_file: _Files, user: User, actor: Actor) -> Shipment:
    values = dict(one.job.values)
    customer = _customer(db, values, on_file, actor)
    vendor = on_file.vendors.get(on_file.plain(values.get("vendor") or ""))
    late = {k: values[k] for k in ("status", "delivered_on") if k in values}
    money = {k: values[k] for k in ("currency", "cost_total", "sell_total") if k in values}
    money.setdefault("currency", settings_store.company(db).base_currency)
    shipment = shipments.create(
        db,
        fields={k: v for k, v in values.items() if k not in _COLUMNS and k not in late},
        customer=customer,
        partner=db.get(Partner, vendor) if vendor else None,
        owner=user,
        contact_email=values.get("customer_email"),
        actor=actor,
    )
    _money(db, shipment, money, actor)
    _finish(db, shipment, late, actor)
    return shipment


def _change(db: Session, one: Plan, on_file: _Files, actor: Actor) -> Shipment:
    shipment, changes = one.shipment, dict(one.changes)
    plain = {k: v for k, v in changes.items() if k not in _COLUMNS and k != "status"}
    if "vendor" in changes:
        plain["partner_id"] = on_file.vendors[on_file.plain(changes["vendor"])]
    if "customer" in changes:
        customer = _customer(db, one.job.values, on_file, actor)
        plain["customer_id"] = customer.id if customer else None
    if "customer_email" in changes:
        plain["contact_email"] = changes["customer_email"]
    if plain:
        shipments.update(db, shipment, plain, actor)
    _money(db, shipment, changes, actor)
    _finish(db, shipment, changes, actor)
    return shipment


def apply(db: Session, file: File, choice: s.JobSheetChoice, user: User) -> s.JobSheetResult:
    """Each job stands alone: one that does not work is passed over and named. The caller commits.

    A first sheet can hold thousands. After a while it stops and says how many are left; asked again it carries on, because
    what is done already is the same by then."""
    started = time.monotonic()
    sheet, actor = look(db, file, choice), Actor.user(user)
    plans, on_file = plan(db, sheet), _Files(db)
    result = s.JobSheetResult(created=0, updated=0, same=0, skipped=[], left=0)
    for one in plans:
        row, title = one.job.rows[0], _describe(one)
        if one.action in ("new", "changed") and time.monotonic() - started > MAX_SECONDS:
            result.left += 1
            continue
        if one.action == "skipped":
            result.skipped.append(s.JobSheetSkipped(row=row, title=title, why=one.why or ""))
            continue
        try:
            with db.begin_nested():
                shipment = one.shipment
                if one.action == "new":
                    shipment = _create(db, one, on_file, user, actor)
                elif one.action == "changed":
                    shipment = _change(db, one, on_file, actor)
                now = {name: _said(value) for name, value in one.job.values.items()}
                shipment.sheet_said = {**(shipment.sheet_said or {}), **now}
                db.flush()
        except HTTPException as exc:
            result.skipped.append(s.JobSheetSkipped(row=row, title=title, why=str(exc.detail)))
            if one.shipment is not None:
                db.refresh(one.shipment)
            continue
        if one.action == "new":
            result.created += 1
        elif one.action == "changed":
            result.updated += 1
        else:
            result.same += 1
    heads = {_title(sheet.grid[sheet.head][i]): f for i, f in sheet.columns.items() if i < len(sheet.grid[sheet.head])}
    wrong = {  # what we took for something, and a person said it is not
        t: "" for i, c in enumerate(sheet.grid[sheet.head]) if (t := _title(c)) in _TITLES and i not in sheet.columns
    }
    remembered = {**_known(db), **wrong, **{t: f for t, f in heads.items() if t}}
    settings_store.put(db, "job_sheet_columns", dict(list(remembered.items())[-300:]))
    if result.created or result.updated:
        text = f"Read {file.filename}: {result.created} shipments added, {result.updated} changed"
        record(db, "workspace", 0, "job_sheet", text, actor)
    return result


# --- Handing one back -------------------------------------------------------------------------------------

_WIDTHS = {
    "customer": 28,
    "vendor": 26,
    "origin": 18,
    "destination": 18,
    "commodity": 30,
    "customer_email": 28,
    "container_no": 20,
}
_OUT = [f for f in FIELDS if f != "route"]


def workbook(db: Session, rows: Sequence[Shipment]) -> bytes:
    """What somebody changes in it can be read back in, and what they left alone stays as it is here."""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    book = openpyxl.Workbook()
    page, hidden = book.active, book.create_sheet(SNAPSHOT)
    page.title, hidden.sheet_state = "Shipments", "veryHidden"
    page.append([FIELDS[name][0] for name in _OUT])
    for n, shipment in enumerate(rows, 2):
        for i, name in enumerate(_OUT, 1):
            value = _now(shipment, name)
            shown = shipments.STATUS_LABELS[value] if name == "status" else value
            cell = page.cell(n, i, shown if shown not in ("", None) else None)
            if isinstance(shown, str):
                cell.data_type = "s"  # a customer called "=1+1" is a name, not a sum
            elif isinstance(shown, date):
                cell.number_format = "dd mmm yyyy"
            elif isinstance(shown, float):
                cell.number_format = "#,##0.00" if name in ("cost_total", "sell_total") else "#,##0.###"
            if value not in ("", None):
                hidden.append([shipment.ref, name, _said(value)])
    for i, name in enumerate(_OUT, 1):
        letter = get_column_letter(i)
        page.column_dimensions[letter].width = _WIDTHS.get(name, 14)
        head = page.cell(1, i)
        head.font, head.fill = Font(bold=True), PatternFill("solid", fgColor="F0EEE9")
        head.alignment = Alignment(vertical="center")
    page.freeze_panes, page.auto_filter.ref = "B2", f"A1:{get_column_letter(len(_OUT))}{max(2, len(rows) + 1)}"
    choices = DataValidation(type="list", formula1=f'"{",".join(shipments.STATUS_LABELS.values())}"', allow_blank=True)
    page.add_data_validation(choices)
    column = get_column_letter(_OUT.index("status") + 1)
    choices.add(f"{column}2:{column}{len(rows) + 500}")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def for_download(db: Session, view: str) -> bytes:
    query = select(Shipment).options(*shipments.LOAD).order_by(Shipment.id)
    if view == "active":
        query = query.where(Shipment.status.not_in(shipments.CLOSED))
    rows = list(db.scalars(query.limit(10_000)).unique())
    return workbook(db, rows)
