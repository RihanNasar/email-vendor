"""What a shipping line reports, in the shapes Maersk, Hapag-Lloyd and MSC really use, and what we make of it."""

from datetime import timedelta

import pytest

from app.automation import config as agent_config
from app.core import outbound
from app.core.db import utcnow
from app.domain import models as m
from app.domain.events import SYSTEM
from app.services import carriers, connections, shipments
from tests import ops
from tests.ops import days, step

API = "/api/v1"


def ship(code, port, ahead, sure="ACT", vessel="Maersk Sana", told=0, **more):
    spot = (
        {"UNLocationCode": port, "location": {"locationName": port}}
        if len(port) == 5
        else {"location": {"locationName": port}}
    )
    return {
        "eventType": "TRANSPORT", "transportEventTypeCode": code, "eventClassifierCode": sure,
        "eventDateTime": f"{days(ahead)}T01:30:00+03:00", "eventCreatedDateTime": f"{days(told)}T00:00:00Z",
        "transportCall": {"modeOfTransport": "VESSEL", "exportVoyageNumber": "550N", "vessel": {"vesselName": vessel}, **spot}, **more,
    }  # fmt: skip


def box(code, port, ahead, number="MSKU1234565", empty=False):
    return {
        "eventType": "EQUIPMENT", "equipmentEventTypeCode": code, "eventClassifierCode": "ACT", "equipmentReference": number,
        "eventDateTime": f"{days(ahead)}T09:00:00+03:00", "eventCreatedDateTime": f"{days(ahead)}T10:00:00Z",
        "emptyIndicatorCode": "EMPTY" if empty else "LADEN",
        "transportCall": {"unLocationCode": port, "modeOfTransport": "TRUCK", "vessel": None}, "eventLocation": {"unLocationCode": port},
    }  # fmt: skip


def paper(code, kind, ahead, reason=None):
    at = f"{days(ahead)}T08:00:00Z"
    return {"eventType": "SHIPMENT", "shipmentEventTypeCode": code, "documentTypeCode": kind, "documentID": "1",
            "eventClassifierCode": "ACT", "eventDateTime": at, "eventCreatedDateTime": at, "reason": reason}  # fmt: skip


@pytest.fixture
def line(monkeypatch):
    """Their server: .events by reference value, .status to fail with, .asked what we asked."""

    class Line:
        events, status, asked, signed_in, page = {}, 200, [], 0, 1000

    def request(method, url, *, headers=None, params=None, data=None, **_):
        if "access_token" in url:
            assert headers["Consumer-Key"] == data["client_id"] == "key-1" and data["client_secret"] == "s3cret"
            Line.signed_in += 1
            return outbound.Answer(200, {}, b'{"access_token": "tok"}')
        Line.asked.append((url, headers, params))
        if Line.status != 200:
            return outbound.Answer(Line.status, {}, b"")
        import json

        value = next(v for k, v in params.items() if k.endswith("Reference"))
        rows, start = Line.events.get(value), int(params.get("cursor", 0))
        if rows is None:
            return outbound.Answer(404, {}, b"")
        more = (
            {"Next-Page": f"https://x.example/events?cursor={start + Line.page}"}
            if start + Line.page < len(rows)
            else {}
        )
        return outbound.Answer(200, more, json.dumps({"events": rows[start : start + Line.page]}).encode())

    Line.events, Line.asked = {}, []
    monkeypatch.setattr(outbound, "request", request)
    return Line


@pytest.fixture
def maersk(db, line):
    sent = {"kind": "carrier", "name": "Maersk", "provider": "maersk", "client_id": "key-1", "client_secret": "s3cret"}
    row = connections.save(db, None, sent, SYSTEM)
    db.commit()
    return row


def job(db, **kw):
    kw = {"carrier": "Maersk Line", "bl_no": "MAEU260029935", "etd": days(-3), "eta": days(20), **kw}
    return ops.shipment(db, **kw)


def ask(db):
    db.query(m.Tracking).update({"next_at": utcnow() - timedelta(minutes=1)})
    db.commit()
    asked = carriers.run(db)
    db.expire_all()
    return asked


def test_a_voyage_with_a_change_of_ship(db, line, maersk):
    row = job(db)
    line.events["260029935"] = [
        box("GTOT", "CNSHA", -8, empty=True), box("GTIN", "CNSHA", -5), ship("DEPA", "CNSHA", -2),
        ship("ARRI", "SGSIN", 5, "EST"), ship("DEPA", "SGSIN", 7, "EST", vessel="Maersk Tigris"), ship("ARRI", "SAJED", 24, "EST", vessel="Maersk Tigris"),
    ]  # fmt: skip
    assert ask(db) == 1 and line.signed_in == 1
    url, headers, params = line.asked[0]
    assert url == "https://api.maersk.com/track-and-trace-private/events"
    assert (
        headers["Authorization"] == "Bearer tok" and params["transportDocumentReference"] == "260029935"
    )  # without MAEU
    row = shipments.get(db, row.id)
    assert (row.status, row.eta, row.container_no, row.vessel) == (
        "in_transit",
        days(24),
        "MSKU1234565",
        "Maersk Sana 550N",
    )
    assert step(row, "departed").done_at and step(row, "departed").note == "Reported by Maersk"
    # The port on the way: neither its departure nor its arrival is ours.
    line.events["260029935"] += [ship("ARRI", "SGSIN", 0), ship("DEPA", "SGSIN", 0)]
    ask(db)
    row = shipments.get(db, row.id)
    assert row.status == "in_transit" and step(row, "arrived").done_at is None


def test_arrival_and_every_box_out_of_the_port(db, line, maersk):
    row = job(db, eta=days(-1), free_days=7)
    two = "TCLU1234568"
    line.events["260029935"] = [ship("DEPA", "CNSHA", -20), ship("ARRI", "SAJED", -2), box("LOAD", "CNSHA", -20), box("LOAD", "CNSHA", -20, two), box("GTOT", "SAJED", -1)]  # fmt: skip
    ask(db)
    row = shipments.get(db, row.id)
    assert row.status == "arrived" and row.free_time_from and row.free_time_stopped_on is None  # one box is still there
    line.events["260029935"].append(box("GTOT", "SAJED", 0, two))
    ask(db)
    row = shipments.get(db, row.id)
    assert step(row, "out_for_delivery").done_at and row.free_time_stopped_on == days(0)
    assert row.status != "delivered"  # that it left the port says nothing about the customer's door


def test_terminals_without_a_port_code(db, line, maersk):
    """Maersk often gives the name of a terminal and nothing else."""
    row = job(db, origin="Tianjin")
    line.events["260029935"] = [
        ship("DEPA", "Tianjin PAC Intl Cntr Terminal", -2),
        ship("ARRI", "Red Sea Gateway Terminal", 0),
    ]
    ask(db)
    row = shipments.get(db, row.id)
    assert step(row, "departed").done_at and step(row, "arrived").done_at is None  # is that Jeddah? Not ours to guess


def test_a_date_somebody_corrected_stays_until_they_change_theirs(db, line, maersk):
    row = job(db)
    line.events["260029935"] = [ship("DEPA", "CNSHA", -2), ship("ARRI", "SAJED", 24, "EST")]
    ask(db)
    shipments.update(db, shipments.get(db, row.id), {"eta": days(30)}, SYSTEM)
    db.commit()
    ask(db)
    assert shipments.get(db, row.id).eta == days(30)
    line.events["260029935"].append(ship("ARRI", "SAJED", 27, "EST", told=1))
    ask(db)
    assert shipments.get(db, row.id).eta == days(27)
    moves = [e.data["to"] for e in db.query(m.Event).filter_by(verb="eta_changed").order_by(m.Event.id)]
    assert moves == [str(days(24)), str(days(30)), str(days(27))]


def test_left_behind_and_then_not(db, line, maersk):
    row = job(db)
    line.events["260029935"] = [box("GTIN", "CNSHA", -5)]
    ask(db)
    row = shipments.get(db, row.id)
    assert row.exception_kind == "missed_departure" and "Maersk shows no departure from Shanghai" in row.exception
    # Somebody has looked at it. It does not come back by itself.
    shipments.update(db, row, {"exception": None}, SYSTEM)
    db.commit()
    ask(db)
    row = shipments.get(db, row.id)
    assert row.exception is None
    other = job(db, bl_no="MAEU260029936")
    line.events["260029936"] = [box("GTIN", "CNSHA", -5)]
    ask(db)
    assert shipments.get(db, other.id).exception
    line.events["260029936"].append(ship("DEPA", "CNSHA", 0))
    ask(db)
    assert shipments.get(db, other.id).exception is None  # we put it there, so we take it away


def test_a_customs_hold_does_not_touch_what_a_person_wrote(db, line, maersk):
    held, written = job(db), job(db, bl_no="MAEU260029936")
    shipments.update(db, written, {"exception": "Customer has not paid"}, SYSTEM)
    db.commit()
    for number in ("260029935", "260029936"):
        line.events[number] = [ship("DEPA", "CNSHA", -2), paper("HOLD", "CUS", -1, "X-ray")]
    ask(db)
    held, written = shipments.get(db, held.id), shipments.get(db, written.id)
    assert (held.exception_kind, held.exception) == ("customs", "Maersk: on hold: customs inspection (X-ray)")
    assert written.exception == "Customer has not paid"
    for number in ("260029935", "260029936"):
        line.events[number].append(paper("RELS", "CUS", 0))
    ask(db)
    assert shipments.get(db, held.id).exception is None
    assert shipments.get(db, written.id).exception == "Customer has not paid"


def test_old_trips_of_the_same_box_do_not_count(db, line, maersk):
    row = job(db, bl_no=None, container_no="MSKU1234565")
    line.events["MSKU1234565"] = [ship("DEPA", "CNSHA", -90), ship("ARRI", "SAJED", -70)]
    ask(db)
    assert shipments.get(db, row.id).status == "planned"


def test_only_shipments_with_a_connected_line_are_asked_about(db, line, maersk):
    job(db, carrier="MSC", bl_no="MEDU12345")
    job(db, carrier=None, bl_no=None, booking_no=None)
    job(db, mode="air")
    assert ask(db) == 0
    assert ask(db) == 0
    job(db, carrier=None)  # the B/L number says whose it is
    assert ask(db) == 1
    agent_config.save(db, carriers.KEY, mode_="off")
    db.commit()
    assert ask(db) == 0


def test_more_than_one_page(db, line, maersk):
    line.page = 2
    row = job(db)
    line.events["260029935"] = [box("GTIN", "CNSHA", -5), box("LOAD", "CNSHA", -2), ship("DEPA", "CNSHA", -2), ship("ARRI", "SAJED", 21, "EST"), box("STUF", "CNSHA", -9)]  # fmt: skip
    ask(db)
    assert len(db.query(m.Tracking).one().events) == 5 and shipments.get(db, row.id).status == "in_transit"


def test_a_refused_key_stops_the_round_and_is_shown(client, db, line, maersk):
    rows = [job(db), job(db, bl_no="MAEU260029936")]
    line.status = 401
    ask(db)
    assert len(line.asked) == 1  # not once per shipment
    shown = client.get(f"{API}/connections").json()[0]
    assert "did not accept the key" in shown["last_error"] and shown["next_try_at"]
    assert "did not accept" in client.get(f"{API}/shipments/{rows[0].id}").json()["tracking"]["error"]
    tried = client.post(f"{API}/connections/{maersk.id}/test").json()
    assert tried["ok"] is False


def test_the_button_on_a_shipment(client, db, line, maersk):
    row, stranger = job(db), job(db, carrier="MSC", bl_no="MEDU12345")
    line.events["260029935"] = [ship("DEPA", "CNSHA", -2), ship("ARRI", "SAJED", 24, "EST")]
    out = client.post(f"{API}/shipments/{row.id}/track").json()
    assert out["status"] == "in_transit"
    assert [(e["text"], e["sure"], e["place"]) for e in out["tracking"]["events"]] == [
        ("Arrived", "EST", "Jeddah"),
        ("Departed", "ACT", "Shanghai"),
    ]
    assert client.post(f"{API}/shipments/{stranger.id}/track").status_code == 409
    assert client.get(f"{API}/shipments/{stranger.id}").json()["tracking"] is None
    assert "knows" in client.post(f"{API}/connections/{maersk.id}/test").json()["message"]


def test_strange_answers_change_nothing(db, line, maersk):
    row = job(db)
    line.events["260029935"] = [{}, {"eventType": "TRANSPORT"}, "text", {"eventType": "TRANSPORT", "transportEventTypeCode": "DEPA", "eventDateTime": "soon"}, ship("DEPA", "CNSHA", 40)]  # fmt: skip
    ask(db)
    assert shipments.get(db, row.id).status == "planned"  # a departure in the future has not happened


def test_the_full_box_through_the_gate_meets_the_cut_off(db, line, maersk):
    row = job(db, etd=days(2))
    row.cutoffs = {"cy": {"due_on": str(days(1)), "source": "email"}}
    db.commit()
    line.events["260029935"] = [box("GTIN", "CNSHA", -1)]
    ask(db)
    assert shipments.get(db, row.id).cutoffs["cy"]["done_at"]
