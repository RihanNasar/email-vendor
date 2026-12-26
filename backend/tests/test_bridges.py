"""CargoWise and SAP, against stand-ins that answer the way those systems do."""

import base64
import gzip
import json
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import outbound
from app.core.db import utcnow
from app.domain import models as m
from app.domain.events import SYSTEM, Actor
from app.main import app
from app.services import cargowise, connections, invoices, sap, shipments
from tests import ops
from tests.ops import days, step

API = "/api/v1"
NS = cargowise.NAMESPACE


class Theirs:
    """Their system: .say is called with (method, url, headers, params, content) and gives (status, headers, body)."""

    def __init__(self, monkeypatch):
        self.got, self.say = [], lambda *_: (200, {}, b"")

        def request(method, url, *, headers=None, params=None, content=None, **_):
            self.got.append((method, url, headers, params, content))
            status, more, body = self.say(method, url, headers, params, content)
            return outbound.Answer(status, httpx.Headers(more), body)

        monkeypatch.setattr(outbound, "request", request)


@pytest.fixture
def theirs(monkeypatch):
    return Theirs(monkeypatch)


def said(status, log=""):
    return cargowise.response(status, log)


def add(client, **body):
    made = client.post(f"{API}/connections", json=body)
    assert made.status_code == 200, made.text
    return made.json()


def cw(client, **more):
    return add(client, kind="cargowise", name="CargoWise", url="https://acme.example/eAdaptor", username="u", password="p",
               enterprise="ACM", server="PRD", company="DXB", **more)  # fmt: skip


def send(db):
    db.expire_all()
    return connections.deliver_due(db)


# --- To CargoWise -----------------------------------------------------------------------------------------


def test_steps_and_dates_go_out_as_their_events(client, db, theirs):
    theirs.say = lambda *_: (200, {}, said("PRS"))
    cw(client)
    job, unknown = ops.shipment(db, external_ref="S00001234", eta=days(9)), ops.shipment(db, eta=days(9))
    for row in (job, unknown):  # one of them CargoWise has never heard of
        shipments.update(db, row, {"eta": days(12)}, SYSTEM_PERSON)
        shipments.complete_milestone(db, row, "departed", actor=SYSTEM_PERSON)
        shipments.complete_milestone(db, row, "picked_up", actor=SYSTEM_PERSON)  # no code for it
    db.commit()
    send(db)
    assert len(theirs.got) == 2
    _, url, headers, _, body = theirs.got[0]
    assert url == "https://acme.example/eAdaptor"
    assert base64.b64decode(headers["Authorization"].split()[1]) == b"u:p"
    root = cargowise.parse(body)
    assert root.tag == f"{{{NS}}}UniversalEvent"
    event = cargowise._child(root, "Event")
    target = cargowise._child(event, "DataContext", "DataTargetCollection", "DataTarget")
    assert (cargowise._text(target, "Type"), cargowise._text(target, "Key")) == ("ForwardingShipment", "S00001234")
    assert cargowise._text(event, "DataContext", "EnterpriseID") == "ACM"
    assert (cargowise._text(event, "EventType"), cargowise._text(event, "IsEstimate")) == ("ARV", "true")
    assert cargowise._text(event, "EventTime") == f"{days(12)}T00:00:00"
    second = cargowise._child(cargowise.parse(theirs.got[1][4]), "Event")
    assert (cargowise._text(second, "EventType"), cargowise._text(second, "IsEstimate")) == ("DEP", "false")
    assert client.get(f"{API}/connections").json()[0]["waiting"] == 0


SYSTEM_PERSON = Actor("user", "Noor")


def test_what_it_refuses_with_a_friendly_200_is_shown_and_can_be_sent_again(client, db, theirs):
    theirs.say = lambda *_: (200, {}, said("ERR", "Shipment S1 is locked by JDOE"))
    row = cw(client, event_codes={"picked_up": "PUP"})
    job = ops.shipment(db, external_ref="S1")
    shipments.complete_milestone(db, job, "picked_up", actor=SYSTEM_PERSON)
    db.commit()
    assert send(db) == 0
    shown = client.get(f"{API}/connections").json()[0]
    assert shown["failed"] == 1 and "locked by JDOE" in shown["refused"][0]["why"]
    theirs.say = lambda *_: (200, {}, said("PRS"))
    assert client.post(f"{API}/connections/{row['id']}/retry").json()["waiting"] == 1
    assert send(db) == 1
    assert b"PUP" in theirs.got[-1][4]


def test_the_test_button(client, theirs):
    row = cw(client)
    theirs.say = lambda *_: (200, {}, said("ERR", "No ForwardingShipment PURSER-TEST-0"))
    assert client.post(f"{API}/connections/{row['id']}/test").json()["ok"] is True
    theirs.say = lambda *_: (401, {}, b"")
    assert client.post(f"{API}/connections/{row['id']}/test").json()["ok"] is False


# --- From CargoWise ------------------------------------------------------------------------------------------


def consol(eta, extra="", key="S00001234"):
    return f"""<?xml version="1.0" encoding="utf-8"?>
<UniversalInterchange xmlns="{NS}" version="1.1"><Header><SenderID>ACM</SenderID></Header><Body><UniversalShipment version="1.1"><Shipment>
 <DataContext><DataSourceCollection><DataSource><Type>ForwardingConsol</Type><Key>C0009</Key></DataSource></DataSourceCollection></DataContext>
 <TransportMode><Code>SEA</Code></TransportMode><VesselName>GULF PEARL</VesselName><VoyageFlightNo>121W</VoyageFlightNo><WayBillNumber>GULF7788</WayBillNumber>
 <ContainerCollection><Container><ContainerNumber>CSQU3054383</ContainerNumber></Container></ContainerCollection>
 <TransportLegCollection>
  <TransportLeg><LegOrder>2</LegOrder><EstimatedArrival>{eta}T06:00:00</EstimatedArrival><EstimatedDeparture>{days(5)}T06:00:00</EstimatedDeparture></TransportLeg>
  <TransportLeg><LegOrder>1</LegOrder><EstimatedArrival>{days(4)}T06:00:00</EstimatedArrival><EstimatedDeparture>{days(-3)}T06:00:00</EstimatedDeparture><ActualDeparture>{days(-2)}T04:00:00</ActualDeparture></TransportLeg>
 </TransportLegCollection>
 <SubShipmentCollection><SubShipment>
  <DataContext><DataSourceCollection><DataSource><Type>ForwardingShipment</Type><Key>{key}</Key></DataSource></DataSourceCollection></DataContext>
  <PortOfOrigin><Code>CNSHA</Code><Name>Shanghai</Name></PortOfOrigin><PortOfDestination><Code>SAJED</Code><Name>Jeddah</Name></PortOfDestination>
  <GoodsDescription>Ceramic tiles</GoodsDescription><TotalWeight>22046.226</TotalWeight><TotalWeightUnit><Code>LB</Code></TotalWeightUnit>
  <OuterPacks>20</OuterPacks><OuterPacksPackageType><Code>PLT</Code></OuterPacksPackageType>
  <OrganizationAddressCollection><OrganizationAddress><AddressType>ConsigneeDocumentaryAddress</AddressType><CompanyName>Al Noor Trading</CompanyName></OrganizationAddress></OrganizationAddressCollection>
  {extra}</SubShipment></SubShipmentCollection>
</Shipment></UniversalShipment></Body></UniversalInterchange>""".encode()


def event(code, at, estimate="false", key="S00001234"):
    return f"""<UniversalEvent xmlns="{NS}"><Event><DataContext><DataSourceCollection><DataSource><Type>ForwardingShipment</Type><Key>{key}</Key>
</DataSource></DataSourceCollection></DataContext><EventTime>{at}T08:00:00</EventTime><EventType>{code}</EventType><IsEstimate>{estimate}</IsEstimate></Event></UniversalEvent>""".encode()


@pytest.fixture
def cargowise_calls(client):
    key = client.post(f"{API}/api-keys", json={"name": "CargoWise", "can_write": True}).json()["key"]
    c = TestClient(app, headers={"Authorization": "Basic " + base64.b64encode(f"CW1:{key}".encode()).decode()})

    def post(body, **headers):
        answer = c.post(f"{API}/system/cargowise", content=body, headers=headers)
        assert answer.status_code == 200, answer.text
        return cargowise.outcome(answer.content)

    return post


def test_a_consol_from_cargowise_becomes_a_shipment_and_later_moves_it(db, cargowise_calls):
    assert cargowise_calls(consol(days(20))) == ("PRS", "S00001234: created")
    job = db.query(m.Shipment).one()
    assert (job.external_ref, job.origin, job.destination, job.mode) == ("S00001234", "Shanghai", "Jeddah", "sea")
    assert (job.weight_kg, job.packages, job.consignee) == (10000, "20 PLT", "Al Noor Trading")
    assert (job.vessel, job.container_no, job.bl_no) == ("GULF PEARL 121W", "CSQU3054383", "GULF7788")
    assert (job.etd, job.eta) == (days(-3), days(20))  # first leg out, last leg in
    assert job.status == "in_transit"
    shipments.update(db, job, {"exception": "Papers missing"}, SYSTEM)
    db.commit()
    packed = gzip.compress(consol(days(24)))
    assert cargowise_calls(packed, **{"Content-Encoding": "gzip"}) == ("PRS", "S00001234: changed")
    db.expire_all()
    job = db.query(m.Shipment).one()
    assert job.eta == days(24) and job.exception == "Papers missing"


def test_events_from_cargowise(db, cargowise_calls):
    job = ops.shipment(db, external_ref="S00001234", etd=days(-9), eta=days(3))
    assert cargowise_calls(event("ARV", days(5), "true")) == ("PRS", "S00001234: changed")
    assert cargowise_calls(event("ARV", days(0))) == ("PRS", "S00001234: changed")
    assert cargowise_calls(event("XYZ", days(0))) == ("PRS", "Nothing in it for us")
    assert cargowise_calls(event("DEP", days(0), key="S9")) == ("PRS", "S9: unknown")
    db.expire_all()
    job = shipments.get(db, job.id)
    assert job.eta == days(5) and step(job, "arrived").done_at


def test_what_cargowise_told_us_is_not_told_back(client, db, theirs, cargowise_calls):
    cw(client)
    cargowise_calls(consol(days(20)))
    cargowise_calls(event("ARV", days(24), "true"))
    send(db)
    assert theirs.got == []


@pytest.mark.parametrize(
    "body, why",
    [
        (b"not xml", "well-formed"),
        (b'<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>', "DOCTYPE"),
        ('<!DOCTYPE x [<!ENTITY a "aaaa">]><x>&a;</x>'.encode("utf-16"), "DOCTYPE"),
        (consol(days(20)).replace(b"Shanghai", b"").replace(b"CNSHA", b""), None),
    ],
)
def test_bad_messages(db, cargowise_calls, body, why):
    status, log = cargowise_calls(body)
    assert (status == "ERR" and why in log) if why else log == "S00001234: unknown"
    assert db.query(m.Shipment).count() == 0


def test_a_small_file_that_unpacks_into_a_huge_one(client):
    key = client.post(f"{API}/api-keys", json={"name": "x", "can_write": True}).json()["key"]
    bomb = gzip.compress(b" " * (cargowise.MAX_BYTES + 10))
    answer = client.post(f"{API}/system/cargowise", content=bomb, headers={"Authorization": f"Bearer {key}", "Content-Encoding": "gzip"})  # fmt: skip
    assert answer.status_code == 413


def test_a_key_is_needed(anon):
    wrong = base64.b64encode(b"CW1:nope").decode()
    for headers in ({}, {"Authorization": f"Basic {wrong}"}, {"Authorization": "Basic %%%"}):
        assert anon.post(f"{API}/system/cargowise", content=b"<x/>", headers=headers).status_code == 401


# --- SAP -------------------------------------------------------------------------------------------------------


def sap_system(client, **more):
    return add(client, kind="sap", name="S/4HANA", url="https://my300.s4hana.example/", username="PURSER", password="p",
               company_code="1010", gl_account="61008000", cost_center="FREIGHT", **more)  # fmt: skip


def answering(existing=(), refuse=None):
    def say(method, url, headers, params, content):
        assert url == "https://my300.s4hana.example/sap/opu/odata/sap/API_SUPPLIERINVOICE_PROCESS_SRV/A_SupplierInvoice"
        if method == "GET":
            body = json.dumps({"d": {"results": [{"SupplierInvoice": x} for x in existing]}}).encode()
            return 200, [("x-csrf-token", "tok"), ("set-cookie", "SAP_SESSIONID=abc; path=/; secure"), ("set-cookie", "ctx=1; path=/")], body  # fmt: skip
        assert headers["X-CSRF-Token"] == "tok" and headers["Cookie"] == "SAP_SESSIONID=abc; ctx=1"
        if refuse:
            return (
                400,
                {},
                json.dumps({"error": {"code": "M8/534", "message": {"lang": "en", "value": refuse}}}).encode(),
            )
        return 201, {}, b'{"d": {"SupplierInvoice": "5105600001"}}'

    return say


def approved(db, who, lines=(("Ocean freight", 1850), ("THC", 600), ("Discount", -50)), **kw):
    bill = ops.bill(db, who, list(lines), issued_on=date(2026, 12, 1), **kw)
    invoices.update(db, bill, {"status": "approved"}, SYSTEM_PERSON)
    db.commit()
    return bill


def test_an_approved_bill_is_parked_in_sap(client, db, theirs):
    theirs.say = answering()
    sap_system(client)
    who = ops.partner(db, erp_code="17300001")
    job = ops.job(db, who, external_ref="S1")
    ops.bill(db, who, [("Freight", 10)], number="NOT-YET")  # nobody approved this one
    approved(db, who, shipment=job)
    assert send(db) == 1
    (look, create) = theirs.got
    assert (
        "SupplierInvoiceIDByInvcgParty eq 'INV-1'" in look[3]["$filter"]
        and "InvoicingParty eq '17300001'" in look[3]["$filter"]
    )
    body = json.loads(create[4])
    assert (body["CompanyCode"], body["InvoicingParty"], body["SupplierInvoiceStatus"]) == ("1010", "17300001", "A")
    assert (body["InvoiceGrossAmount"], body["DocumentCurrency"], body["DocumentDate"]) == ("2400.00", "USD", "/Date(1796083200000)/")  # fmt: skip
    items = body["to_SupplierInvoiceItemGLAcct"]["results"]
    assert [(i["SupplierInvoiceItemAmount"], i["DebitCreditCode"], i["GLAccount"]) for i in items] == [
        ("1850.00", "S", "61008000"), ("600.00", "S", "61008000"), ("50.00", "H", "61008000"),
    ]  # fmt: skip
    assert items[0]["SupplierInvoiceItemText"] == f"{job.ref} S1 Ocean freight"


def test_a_bill_sap_has_already_is_not_sent_twice(client, db, theirs):
    theirs.say = answering(existing=["5105600001"])
    sap_system(client)
    approved(db, ops.partner(db, erp_code="17300001"))
    assert send(db) == 1 and [x[0] for x in theirs.got] == ["GET"]


def test_a_vendor_without_a_sap_number_waits_for_one(client, db, theirs):
    theirs.say = answering()
    row, who = sap_system(client), ops.partner(db)
    approved(db, who)
    assert send(db) == 0 and theirs.got == []
    assert "no SAP number" in client.get(f"{API}/connections").json()[0]["refused"][0]["why"]
    assert client.patch(f"{API}/partners/{who.id}", json={"erp_code": "17300001"}).json()["erp_code"] == "17300001"
    client.post(f"{API}/connections/{row['id']}/retry")
    assert send(db) == 1


def test_what_sap_says_is_passed_on(client, db, theirs):
    theirs.say = answering(refuse="Posting period 012 2026 is not open")
    sap_system(client)
    approved(db, ops.partner(db, erp_code="1"))
    send(db)
    assert "Posting period 012 2026 is not open" in client.get(f"{API}/connections").json()[0]["last_error"]


def test_an_approval_taken_back_in_time_sends_nothing(client, db, theirs):
    theirs.say = answering()
    sap_system(client)
    bill = approved(db, ops.partner(db, erp_code="1"))
    invoices.update(db, bill, {"status": "received"}, SYSTEM_PERSON)
    db.commit()
    send(db)
    assert theirs.got == []


def test_the_tax_line_is_left_to_sap(db):
    who = ops.partner(db, erp_code="1")
    bill = ops.bill(db, who, [("Freight", 1000), ("VAT 15%", 150)])
    base = {"company_code": "1010", "gl_account": "6"}
    plain = sap.document(bill, base, date(2026, 12, 2))
    taxed = sap.document(bill, base | {"tax_code": "V1", "post": True}, date(2026, 12, 2))
    assert len(plain["to_SupplierInvoiceItemGLAcct"]["results"]) == 2 and not plain["TaxIsCalculatedAutomatically"]
    (item,) = taxed["to_SupplierInvoiceItemGLAcct"]["results"]
    assert (
        item["TaxCode"] == "V1" and taxed["InvoiceGrossAmount"] == "1150.00" and taxed["SupplierInvoiceStatus"] == "5"
    )


@pytest.mark.parametrize("kind, said_", [("cargowise", "user name"), ("sap", "user name")])
def test_what_is_missing_is_said(client, kind, said_):
    answer = client.post(f"{API}/connections", json={"kind": kind, "name": "x", "url": "https://a.example"})
    assert answer.status_code == 400 and said_ in answer.json()["detail"]


def test_an_old_bill_still_goes_when_sap_is_back(client, db, theirs):
    """Alarms go stale after a day. Bills do not."""
    theirs.say = answering()
    sap_system(client)
    approved(db, ops.partner(db, erp_code="1"))
    db.query(m.Delivery).update({"created_at": utcnow() - timedelta(days=2)})
    db.commit()
    assert send(db) == 1
