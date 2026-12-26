"""What is in an attached file: its text, what kind of document it is, and the numbers on it."""

import csv
import io
import logging
import re
import threading
import time
import warnings
import zipfile
from typing import Any, Optional

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai import client, edi, rules
from app.ai.extract import SAFETY, plain, wrap
from app.domain.models import File
from app.domain.schemas import DocType

log = logging.getLogger(__name__)

MAX_BYTES = 30 * 1024 * 1024
MAX_TEXT = 50_000
MAX_PAGES = 15
MAX_SECONDS = 15  # per file; a crafted PDF can keep a parser busy for ever
MAX_UNZIPPED = 60 * 1024 * 1024
MAX_PIXELS = 60_000_000
SCAN_PAGES = 3
IMAGE_SIDE = 2000
# Smaller pictures are logos and icons.
MIN_IMAGE_BYTES = 20 * 1024

# pdfium keeps global state and crashes when two threads use it at once.
_pdfium_lock = threading.Lock()


# --- Text -------------------------------------------------------------------------------


def _is_safe_zip(data: bytes) -> bool:
    """Word and Excel files are zips. zipfile never reads past the declared sizes, so those can be trusted."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            entries = z.infolist()
            return len(entries) <= 5000 and sum(e.file_size for e in entries) <= MAX_UNZIPPED
    except zipfile.BadZipFile:
        return False


def _kind(data: bytes, filename: str) -> str:
    """By content first: names and types in mail are often wrong."""
    ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if b"%PDF" in data[:1024]:
        return "pdf"
    if data[:4] == b"PK\x03\x04":
        if not _is_safe_zip(data):
            return "unsafe"
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = set(z.namelist())
        return "word" if "word/document.xml" in names else "excel" if "xl/workbook.xml" in names else "other"
    if data[:3] in (b"\x89PN", b"\xff\xd8\xff", b"GIF") or data[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image"
    if ext == "eml":
        return "mail"
    if data[:3] in (b"ISA", b"UNA", b"UNB") or ext in ("x12", "edi", "210", "310"):
        return "edi" if edi.is_edi(_plain_text(data)) else "text"
    if ext in ("csv", "tsv", "txt", "text", "xml", "json"):
        return "csv" if ext in ("csv", "tsv") else "text"
    return "other"


def _pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    started, parts = time.monotonic(), []
    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted and not reader.decrypt(""):
        return ""
    for page in reader.pages[:MAX_PAGES]:
        parts.append(page.extract_text() or "")
        if sum(map(len, parts)) > MAX_TEXT or time.monotonic() - started > MAX_SECONDS:
            break
    return "\n\n".join(parts)


def _word_text(data: bytes) -> str:
    import docx
    from docx.table import Table

    parts, size = [], 0
    for block in docx.Document(io.BytesIO(data)).iter_inner_content():
        if isinstance(block, Table):
            text = "\n".join(" | ".join(c.text.strip() for c in row.cells) for row in block.rows)
        else:
            text = block.text
        parts.append(text)
        size += len(text)
        if size > MAX_TEXT:
            break
    return "\n".join(parts)


def _excel_text(data: bytes) -> str:
    import openpyxl

    started, lines, size = time.monotonic(), [], 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # styles and validations openpyxl does not know
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        try:
            for sheet in book.worksheets[:8]:
                for row in sheet.iter_rows(max_row=1000, max_col=40, values_only=True):
                    cells = [str(c).strip() for c in row if c is not None and str(c).strip()]
                    if cells:
                        lines.append(" | ".join(cells))
                        size += len(lines[-1])
                    if size > MAX_TEXT or time.monotonic() - started > MAX_SECONDS:
                        return "\n".join(lines)
        finally:
            book.close()
    return "\n".join(lines)


def _plain_text(data: bytes) -> str:
    encodings = ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def _csv_text(data: bytes) -> str:
    text = _plain_text(data)[: MAX_TEXT * 2]
    try:
        rows = csv.reader(io.StringIO(text), csv.Sniffer().sniff(text[:4000], delimiters=",;\t|"))
        return "\n".join(" | ".join(c.strip() for c in row if c.strip()) for row in rows)
    except csv.Error:
        return text


def _mail_text(data: bytes) -> str:
    from app.mail.parser import parse

    mail = parse(data)
    return f"From: {mail.from_name or ''} <{mail.from_email}>\nSubject: {mail.subject}\n\n{mail.text}"


_READERS = {
    "pdf": _pdf_text,
    "word": _word_text,
    "excel": _excel_text,
    "csv": _csv_text,
    "text": _plain_text,
    "edi": lambda data: edi.as_text(_plain_text(data)),
    "mail": _mail_text,
}


def read_text(data: bytes, filename: str) -> str:
    """Empty when there is no text to be had."""
    if not data or len(data) > MAX_BYTES:
        return ""
    try:
        reader = _READERS.get(_kind(data, filename))
        text = reader(data) if reader else ""
    except Exception as exc:  # damaged files are common, and parsers fail in many ways
        log.info("Could not read text from a file: %s", type(exc).__name__)
        return ""
    text = text[: MAX_TEXT * 2].replace("\x00", "").encode("utf-8", "replace").decode("utf-8")
    return re.sub(r"\n{3,}", "\n\n", text).strip()[:MAX_TEXT]


# --- Pictures for the model -------------------------------------------------------------


def _shrink(image) -> bytes:
    image = image.convert("RGB")
    image.thumbnail((IMAGE_SIDE, IMAGE_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=85)
    return out.getvalue()


def _pdf_pictures(data: bytes) -> list[bytes]:
    import pypdfium2

    result = []
    with _pdfium_lock:
        pdf = pypdfium2.PdfDocument(data)
        try:
            for i in range(min(len(pdf), SCAN_PAGES)):
                page = pdf[i]
                # The page sets its own size, and a huge one would fill the memory.
                scale = min(2.0, IMAGE_SIDE / max(*page.get_size(), 1))
                result.append(_shrink(page.render(scale=scale).to_pil()))
                page.close()
        finally:
            pdf.close()
    return result


def pictures(data: bytes, filename: str) -> list[client.Image]:
    if not data or len(data) > MAX_BYTES:
        return []
    try:
        kind = _kind(data, filename)
        if kind == "pdf":
            return [("image/jpeg", p) for p in _pdf_pictures(data)]
        if kind == "image" and len(data) >= MIN_IMAGE_BYTES:
            from PIL import Image

            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height <= MAX_PIXELS:
                    return [("image/jpeg", _shrink(image))]
    except Exception as exc:
        log.info("Could not turn a file into pictures: %s", type(exc).__name__)
    return []


# --- What kind of document ----------------------------------------------------------------

_TITLES = {
    "air_waybill": r"\bair\s*way\s*bill\b",
    "bill_of_lading": r"\bbills?\s+of\s+lading\b|\bsea\s*way\s*bill\b",
    "packing_list": r"\bpacking\s+(?:list|slip)\b",
    "certificate_of_origin": r"\bcertificate\s+of\s+origin\b",
    "customs_declaration": r"\b(?:customs|import|export)\s+declaration\b|\bbayan\b|\bentry\s+summary\b",
    "proof_of_delivery": r"\bproof\s+of\s+delivery\b|\bdelivery\s+(?:note|receipt)\b",
    "commercial_invoice": r"\b(?:commercial|proforma|pro\s+forma)\s+invoice\b",
    "vendor_invoice": r"\b(?:(?:freight|service|tax)\s+)?invoice\b",
}
_NAMES = {
    "air_waybill": {"awb", "hawb", "mawb"},
    "bill_of_lading": {"bl", "hbl", "mbl", "bol", "obl", "lading"},
    "packing_list": {"pl", "packing", "packinglist"},
    "certificate_of_origin": {"coo", "co"},
    "customs_declaration": {"declaration", "sad"},
    "proof_of_delivery": {"pod"},
    "commercial_invoice": {"ci"},
    "vendor_invoice": {"inv"},
}
_SERVICE_CHARGES = re.compile(
    r"\b(?:ocean|air|sea|road) freight\b|\bthc\b|\bterminal handling\b|\bfreight charges?\b|\btrucking\b"
    r"|\bhandling fee\b|\bdemurrage\b|\bdetention\b|\bclearance (?:fee|charges?)\b|\bdocumentation fee\b"
    r"|\b(?:fuel|bunker) surcharge\b",
    re.IGNORECASE,
)
_GOODS = re.compile(
    r"\bh\.?s\.? ?code\b|\bunit price\b|\bcountry of origin\b|\bconsignee\b|\bincoterms?\b|\bfob\b|\bcif\b",
    re.IGNORECASE,
)


def _which_invoice(text: str) -> str:
    """A bill for a service, or an invoice for the goods themselves."""
    goods, services = len(_GOODS.findall(text)), len(_SERVICE_CHARGES.findall(text))
    return "commercial_invoice" if goods > services else "vendor_invoice"


def recognise(filename: str, text: str) -> tuple[str, float]:
    """(document type, how sure)."""
    top = text[:700]
    # The title comes first. A packing list may well mention the bill of lading further down.
    hits = [(m.start(), -len(m[0]), kind) for kind, p in _TITLES.items() if (m := re.search(p, top, re.IGNORECASE))]
    from_text = min(hits)[2] if hits else None

    name = re.sub(r"[^a-z0-9]+", " ", filename.lower().rsplit(".", 1)[0])
    words = set(name.split()) | set(re.split(r"[\d ]+", name))
    from_name = next((kind for kind, p in _TITLES.items() if re.search(p, name)), None)
    from_name = from_name or next((kind for kind, known in _NAMES.items() if words & known), None)

    if from_text == "vendor_invoice":
        from_text = _which_invoice(text)
    if from_name == "vendor_invoice" and text:
        from_name = _which_invoice(text)
    if from_text and from_name:
        return from_text, 0.95 if from_text == from_name else 0.7
    if from_text:
        return from_text, 0.85
    return (from_name, 0.6) if from_name else ("other", 0.3)


# --- Numbers on the page ------------------------------------------------------------------

_BL_NO = re.compile(
    r"\b(?:b\s*/?\s*l|bill of lading|air\s?way\s?bill|[mh]?awb|[mh]bl)\s*(?:no\.?|number|#)\s*[:.#]?\s*"
    r"([A-Z0-9][A-Z0-9\-]{5,24})\b",
    re.IGNORECASE,
)
_PARTIES = {
    "shipper": r"(?m)^[ \t|]*(?:shipper|exporter|seller)\b[^:\n|]{0,20}[:|\n][ \t|]*([^\n|]{3,120})",
    "consignee": r"(?m)^[ \t|]*(?:consignee|importer|buyer)\b[^:\n|]{0,20}[:|\n][ \t|]*([^\n|]{3,120})",
}


def _containers(text: str) -> list[str]:
    from app.services.shipments import container_check

    found = ("".join(m.groups()) for m in re.finditer(r"\b([A-Z]{3}[UJZ])[ \-]?(\d{6})[ \-]?(\d)\b", text))
    return [n for n in dict.fromkeys(found) if container_check(n)]


def fields_from_text(text: str, doc_type: str) -> dict[str, Any]:
    """Only what is plainly labelled."""
    found: dict[str, Any] = {}
    if boxes := _containers(text):
        found["container_no"] = ", ".join(boxes[:10])
    for m in _BL_NO.finditer(text):
        if sum(c.isdigit() for c in m[1]) >= 3:
            found["bl_no"] = m[1].upper()
            break
    for name, pattern in _PARTIES.items():
        if m := re.search(pattern, text, re.IGNORECASE):
            found[name] = rules.squash(m[1]).strip(" :,-")[:255]
    reading = rules.read_request(text)
    found |= {name: reading.fields[name] for name in ("weight_kg", "packages", "hs_code") if name in reading.fields}
    if "invoice" in doc_type:
        if invoice := rules.read_invoice(text):
            found |= {"invoice_no": invoice.number, "total": invoice.total, "currency": invoice.currency}
        elif number := rules.invoice_number(text):
            found["invoice_no"] = number
    return found


class _Document(BaseModel):
    doc_type: DocType
    confidence: float = Field(description="0 to 1, how sure the document type is")
    container_no: Optional[str]
    bl_no: Optional[str] = Field(description="Bill of lading or air waybill number")
    weight_kg: Optional[float] = Field(description="Total gross weight in kilograms")
    packages: Optional[str] = Field(description='Total count and kind, like "20 pallets"')
    invoice_no: Optional[str]
    total: Optional[float]
    currency: Optional[str]
    shipper: Optional[str]
    consignee: Optional[str]
    hs_code: Optional[str]
    text: Optional[str] = Field(description="When reading pictures: all text on them, line by line. Otherwise null.")


_SYSTEM = (
    "You read shipping documents for a freight company: say what kind of document it is and copy the key details. "
    "vendor_invoice is a bill for a service such as freight or clearance; commercial_invoice is for the goods "
    "themselves. Use null for anything the document does not state.\n\n"
    f"{SAFETY} This also holds for text inside pictures."
)


def _bare(text: str) -> str:
    return re.sub(r"[\W_]", "", plain(text))


def _checked(doc: _Document, text: str) -> dict[str, Any]:
    """Keeps only what can be found in the text."""
    source, numbers = _bare(text), rules.numbers_in(text)
    found: dict[str, Any] = {}
    for name in ("container_no", "bl_no", "packages", "invoice_no", "shipper", "consignee", "hs_code"):
        value = rules.squash(getattr(doc, name) or "")
        if value and _bare(value) and _bare(value) in source:
            found[name] = value[:255]
    if doc.weight_kg and round(doc.weight_kg, 2) in numbers:
        found["weight_kg"] = doc.weight_kg
    if doc.total and round(doc.total, 2) in numbers:
        found["total"] = doc.total
        if currency := rules.parse_currency(doc.currency or ""):
            found["currency"] = currency
    return found


def analyse(db: Session, file: File, *, thread_id: Optional[int] = None) -> None:
    """Fills text, doc_type, doc_confidence and extracted. A type a person chose stays."""
    from app.services import files

    chosen_by_hand = file.doc_type is not None and file.doc_confidence is None
    data = files.load(db, file) or b""
    text = read_text(data, file.filename)
    if _kind(data, file.filename) == "edi":
        # Written for machines: nothing here is for a model to interpret.
        found = edi.read(_plain_text(data))
        file.text, file.extracted = text or None, {"edi": found.kind if found else "EDI"}
        if not chosen_by_hand:
            file.doc_type, file.doc_confidence = ("vendor_invoice" if found and found.invoices else "other"), 1.0
        db.flush()
        return
    doc_type, sure = recognise(file.filename, text)
    found = fields_from_text(text, doc_type) if text else {}

    scan = len(text) < 50
    images = pictures(data, file.filename) if scan and client.enabled() else []
    if images or not scan:
        content = "The document is in the pictures." if images else wrap(text, "document")
        doc = client.complete_json(
            db,
            operation="read_document",
            system=_SYSTEM,
            user=f"File name: {rules.squash(file.filename)[:200]}\n\n{content}",
            schema=_Document,
            thread_id=thread_id,
            images=images,
        )
        if doc:
            if images:
                text = (doc.text or "").replace("\x00", "")[:MAX_TEXT] or text
            found |= _checked(doc, text)
            if sure < 0.85:
                doc_type = doc.doc_type
                sure = round(min(max(doc.confidence, 0.0), 0.75 if images else 0.95), 2)

    file.text = text or None
    file.extracted = found
    if not chosen_by_hand:
        file.doc_type, file.doc_confidence = doc_type, sure
    db.flush()
