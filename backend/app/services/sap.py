"""Puts vendor bills that a person approved here into SAP S/4HANA, through its own supplier invoice service
(API_SUPPLIERINVOICE_PROCESS_SRV). No program in between.

A bill arrives in SAP parked unless somebody chose otherwise, so nothing is posted to the books without a look in SAP.
Before sending we ask SAP whether it has this bill, because a second copy would be paid twice.
"""

import base64
import json
from datetime import UTC, date, datetime
from http.cookies import SimpleCookie
from typing import Any, Optional

from fastapi import HTTPException

from app.core import outbound
from app.domain.models import Event, Invoice
from app.services.cargowise import Refused
from app.services.invoices import charge_key

TOPICS = ("invoice.approved",)
SERVICE = "/sap/opu/odata/sap/API_SUPPLIERINVOICE_PROCESS_SRV"
PARKED, POSTED = "A", "5"


def check_setup(config: dict[str, Any], hidden: dict[str, str]) -> None:
    if not (hidden.get("url") and hidden.get("username") and hidden.get("password")):
        raise HTTPException(400, "Fill in the address of your SAP system, the user name and the password.")
    if not config.get("company_code") or not config.get("gl_account"):
        raise HTTPException(400, "Fill in the company code and the G/L account freight costs go to.")


def _day(value: date) -> str:
    return f"/Date({int(datetime(value.year, value.month, value.day, tzinfo=UTC).timestamp() * 1000)})/"


def document(invoice: Invoice, config: dict[str, Any], today: date) -> dict[str, Any]:
    """Raises Refused for what only a person can put right."""
    vendor = invoice.partner
    if not vendor.erp_code:
        raise Refused(f"{vendor.company} has no SAP number yet. Add it on the vendor's page, then send this again")
    if invoice.total <= 0:
        raise Refused(f"{invoice.number} is not a bill to pay")
    job = invoice.shipment
    about = " ".join(x for x in (job.ref, job.external_ref) if x) if job else ""
    # With automatic tax SAP works it out from the tax code. The vendor's own tax line would count it twice.
    lines = [x for x in invoice.lines if not (config.get("tax_code") and charge_key(x["label"])[0] == "tax")]
    items = [
        {
            "SupplierInvoiceItem": str(n),
            "CompanyCode": config["company_code"],
            "GLAccount": config["gl_account"],
            **({"CostCenter": config["cost_center"]} if config.get("cost_center") else {}),
            **({"TaxCode": config["tax_code"]} if config.get("tax_code") else {}),
            "DocumentCurrency": invoice.currency,
            "SupplierInvoiceItemAmount": f"{abs(line['amount']):.2f}",
            "DebitCreditCode": "S" if line["amount"] >= 0 else "H",  # Soll, Haben
            "SupplierInvoiceItemText": f"{about} {line['label']}".strip()[:50],
            "AssignmentReference": (job.ref if job else "")[:18],
        }
        for n, line in enumerate(lines, 1)
    ]
    return {
        "CompanyCode": config["company_code"],
        "DocumentDate": _day(invoice.issued_on or invoice.created_at.date()),
        "PostingDate": _day(today),
        "SupplierInvoiceIDByInvcgParty": invoice.number[:16],
        "InvoicingParty": vendor.erp_code,
        "DocumentCurrency": invoice.currency,
        "InvoiceGrossAmount": f"{invoice.total:.2f}",
        "DocumentHeaderText": (about or "Purser")[:25],
        "TaxIsCalculatedAutomatically": bool(config.get("tax_code")),
        "SupplierInvoiceStatus": POSTED if config.get("post") else PARKED,
        "to_SupplierInvoiceItemGLAcct": {"results": items},
    }


def message(db, config: dict[str, Any], event: Event, today: date) -> Optional[dict[str, Any]]:
    row = db.get(Invoice, event.entity_id) if event.entity_type == "invoice" else None
    # Somebody may have taken the approval back since.
    return document(row, config, today) if row and row.status in ("approved", "paid") else None


# --- Talking to it ----------------------------------------------------------------------------------------


def _headers(hidden: dict[str, str], config: dict[str, Any]) -> dict[str, str]:
    login = base64.b64encode(f"{hidden.get('username', '')}:{hidden.get('password', '')}".encode()).decode()
    client = {"sap-client": config["client"]} if config.get("client") else {}
    return {"Authorization": f"Basic {login}", "Accept": "application/json", **client}


def _address(hidden: dict[str, str], path: str) -> str:
    return f"{hidden['url'].split('/sap/opu/')[0].rstrip('/')}{SERVICE}/{path}"


def _quoted(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def said(answer: outbound.Answer) -> str:
    try:
        message_ = json.loads(answer.content)["error"]["message"]
        return " ".join(str(message_["value"] if isinstance(message_, dict) else message_).split())[:300]
    except (ValueError, KeyError, TypeError):
        return ""


def send(hidden: dict[str, str], config: dict[str, Any], body: dict[str, Any]) -> outbound.Answer:
    """Raises Refused when SAP will not take it as it is. Sending one that SAP has already does nothing."""
    where = " and ".join(
        f"{name} eq {_quoted(body[name])}"
        for name in ("SupplierInvoiceIDByInvcgParty", "InvoicingParty", "CompanyCode")
    )
    first = outbound.request(
        "GET",
        _address(hidden, "A_SupplierInvoice"),
        headers={**_headers(hidden, config), "X-CSRF-Token": "Fetch"},
        params={
            "$filter": f"{where} and IsReversed eq false",
            "$select": "SupplierInvoice,FiscalYear",
            "$top": "1",
            "$format": "json",
        },
        timeout=60,
    )
    if first.status != 200:
        return first  # the login, or the service is not switched on: that is for the connection, not for this bill
    found = first.json()
    if (found.get("d") or {}).get("results") if isinstance(found, dict) else None:
        return first
    cookies = SimpleCookie()
    for line in first.headers.get_list("set-cookie") if hasattr(first.headers, "get_list") else []:
        cookies.load(line)
    headers = {
        **_headers(hidden, config),
        "Content-Type": "application/json",
        "X-CSRF-Token": first.headers.get("x-csrf-token") or "",
        **({"Cookie": "; ".join(f"{k}={v.value}" for k, v in cookies.items())} if cookies else {}),
    }
    answer = outbound.request(
        "POST", _address(hidden, "A_SupplierInvoice"), headers=headers, content=json.dumps(body).encode(), timeout=60
    )
    if 400 <= answer.status < 500 and answer.status not in (401, 403, 404, 408, 429):
        raise Refused(f"SAP did not take {body['SupplierInvoiceIDByInvcgParty']}: {said(answer) or answer.status}")
    return answer


def try_out(hidden: dict[str, str], config: dict[str, Any]) -> tuple[bool, str]:
    try:
        answer = outbound.request(
            "GET",
            _address(hidden, "A_SupplierInvoice"),
            headers=_headers(hidden, config),
            params={"$top": "1", "$format": "json"},
            timeout=30,
        )
    except outbound.Unreachable as exc:
        return False, f"{exc}."
    if answer.status == 200:
        return (
            True,
            "SAP answers and lets us read supplier invoices. Whether we may add them shows with the first bill.",
        )
    if answer.status in (401, 403):
        return False, "SAP did not accept the user, or the user may not use the supplier invoice service."
    if answer.status == 404:
        return (
            False,
            "The supplier invoice service is not switched on in this SAP system (API_SUPPLIERINVOICE_PROCESS_SRV).",
        )
    return False, f"SAP answered with an error ({answer.status}). {said(answer)}".strip()
