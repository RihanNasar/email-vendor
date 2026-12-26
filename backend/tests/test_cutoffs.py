from datetime import date, timedelta

import pytest

from app.automation import config as agent_config
from app.automation import runner
from app.core.db import utcnow
from app.domain import models as m
from app.domain.events import SYSTEM, history
from app.services import cutoffs, insights, shipments
from tests import ops
from tests.ops import days
from tests.test_mail import take_in

API = "/api/v1/shipments"
TODAY = date(2027, 1, 4)


def put(db, row, **codes):
    row.cutoffs = {c: {"due_on": days(n).isoformat(), "due_time": "17:00", "source": "email"} for c, n in codes.items()}
    db.commit()
    return row


def written(db, kind):
    db.expire_all()
    return db.query(m.OutboxItem).filter_by(kind=kind).order_by(m.OutboxItem.id).all()


# --- Reading ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Booking confirmed.\nSI cut-off: 12 Jan 2027 17:00\nVGM cut off: 13 Jan 2027 1200 hrs\nCY closing: 14/01/2027 6pm",
            {"si": ("2027-01-12", "17:00"), "vgm": ("2027-01-13", "12:00"), "cy": ("2027-01-14", "18:00")},
        ),
        ("SI and VGM cut-off is 12 January at 5:30 pm.", {"si": ("2027-01-12", "17:30"), "vgm": ("2027-01-12", "17:30")}),
        ("The cut-off for VGM is 2027-01-13.", {"vgm": ("2027-01-13", None)}),
        ("Shipping instructions deadline 12 Jan, gate-in closing 14 Jan", {"si": ("2027-01-12", None), "cy": ("2027-01-14", None)}),
        ("Documentation Cut-Off Date: 12-Jan-2027", {"si": ("2027-01-12", None)}),
        ("The deadline for your rate is 12 Jan.", {}),
        ("VGM was fine. The deadline to pay is 12 Jan 2027.", {}),
        ("SI cut-off to be advised", {}),
        ("SI cut-off: 12 Jan 2019", {}),
    ],
)  # fmt: skip
def test_reads_booking_confirmations(text, expected):
    assert {k: (v["due_on"], v["due_time"]) for k, v in cutoffs.read(text, TODAY).items()} == expected


def booking(db, **kw):
    line = ops.partner(db, "Gulf Line")
    return line, ops.shipment(db, partner=line, booking_no="GLB7741205", **kw)


def cut_mail(db, sender, on, subject="Booking confirmation GLB7741205"):
    take_in(db, sender=sender, subject=subject, text=f"Dear all,\n\nVGM cut-off: {on:%d %b %Y} 12:00\n\nRegards")
    db.expire_all()


def test_a_booking_email_fills_them_in(db):
    line, row = booking(db)
    cut_mail(db, line.email, days(5))
    assert row.cutoffs["vgm"]["due_on"] == days(5).isoformat() and row.cutoffs["vgm"]["source"] == "email"
    assert row.cutoffs["vgm"]["evidence"] == f"VGM cut-off: {days(5):%d %b %Y} 12:00"
    cut_mail(db, line.email, days(7))  # the carrier moved it
    assert row.cutoffs["vgm"]["due_on"] == days(7).isoformat()
    assert any("it was" in e.text for e in history(db, "shipment", row.id))


def test_a_date_set_by_a_person_is_not_replaced(client, db):
    line, row = booking(db)
    client.patch(f"{API}/{row.id}/cutoffs/vgm", json={"due_on": days(4).isoformat()})
    cut_mail(db, line.email, days(6))
    assert row.cutoffs["vgm"]["due_on"] == days(4).isoformat()
    assert any("Check which is right" in e.text for e in history(db, "shipment", row.id))


def test_strangers_cannot_set_them(db):
    _, row = booking(db)
    cut_mail(db, "stranger@evil.example", days(5))
    assert row.cutoffs == {}


# --- On the shipment -------------------------------------------------------------------------------


def test_only_what_leaves_on_a_ship_or_plane_has_them(client, db):
    def seen(row):
        return [c["code"] for c in client.get(f"{API}/{row.id}").json()["cutoffs"]]

    assert seen(ops.shipment(db)) == ["si", "vgm", "cy"]
    assert seen(ops.shipment(db, mode="air")) == ["si", "cy"]
    road = ops.shipment(db, mode="road")
    assert seen(road) == []
    assert client.patch(f"{API}/{road.id}/cutoffs/si", json={"done": True}).status_code == 404


def test_change_confirm_and_tick_off(client, db):
    row = put(db, ops.shipment(db), si=1)
    url = f"{API}/{row.id}/cutoffs/si"
    out = client.patch(url, json={"due_on": days(1).isoformat(), "due_time": "17:00"}).json()["cutoffs"][0]
    assert out["source"] == "user"
    assert client.patch(url, json={"due_time": "5pm"}).status_code == 422
    out = client.patch(url, json={"done": True}).json()
    assert out["cutoffs"][0]["done_at"] and "instructions" not in out["next_step"]
    assert client.patch(url, json={"done": False}).json()["next_step"] == "Send shipping instructions"
    assert client.patch(url, json={"due_on": None}).json()["cutoffs"][0]["due_time"] is None


def test_the_next_step_and_today_say_so_until_it_leaves(db):
    row = put(db, ops.shipment(db, etd=days(5), eta=days(30)), vgm=1, cy=3)
    assert shipments.next_step(row) == ("Send the verified weight (VGM)", days(1))
    assert shipments.attention(row) == "cutoff"
    item = next(i for i in insights.desk(db).items if i.key == f"shipment-{row.id}")
    assert item.severity == "soon" and "tomorrow at 17:00" in item.detail
    put(db, row, vgm=-1)
    assert next(i for i in insights.desk(db).items if i.key == f"shipment-{row.id}").severity == "over"
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    assert cutoffs.pending(row) == [] and shipments.attention(row) != "cutoff"


# --- The agents ------------------------------------------------------------------------------------------


def test_the_customer_is_asked_once_for_what_is_theirs(db):
    row = put(db, ops.shipment(db, contact_email="sara@alnoor.example"), si=2, vgm=3, cy=3)
    runner.run_all(db)
    runner.run_all(db)
    (mail,) = written(db, "cutoff_reminder")
    assert mail.status == "pending" and "VGM" in mail.body and "Shipping instructions" in mail.body
    assert "to the port" not in mail.body  # moving the box is our job
    row.cutoffs = {k: {**v, "done_at": utcnow().isoformat()} for k, v in row.cutoffs.items()}
    db.commit()
    runner.run_all(db)
    assert written(db, "cutoff_reminder")[0].status == "dismissed"


def test_not_asked_too_early_or_too_late(db):
    put(db, ops.shipment(db, contact_email="a@x.example"), si=9)
    put(db, ops.shipment(db, contact_email="b@x.example"), si=-1)
    runner.run_all(db)
    assert written(db, "cutoff_reminder") == []


def test_customers_hear_about_departure_and_arrival(db):
    row = ops.shipment(db, contact_email="sara@alnoor.example", etd=days(-1), eta=days(20))
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    db.commit()
    runner.run_all(db)
    runner.run_all(db)
    (mail,) = written(db, "status_update")
    assert (mail.author, mail.status) == ("customer_updates", "pending") and "Departed" in mail.reason
    # Nobody sent it, and now it has arrived: one mail with the newest facts, not two.
    shipments.complete_milestone(db, row, "arrived", actor=SYSTEM)
    db.commit()
    runner.run_all(db)
    old, new = written(db, "status_update")
    assert old.status == "dismissed" and new.status == "pending" and "Arrived" in new.reason


def test_customers_hear_about_real_delays_only(db):
    row = ops.shipment(db, contact_email="sara@alnoor.example", etd=days(-1), eta=days(20))
    shipments.update(db, row, {"eta": days(21)}, SYSTEM)
    db.commit()
    runner.run_all(db)
    assert written(db, "status_update") == []
    shipments.update(db, row, {"eta": days(26)}, SYSTEM)
    db.commit()
    runner.run_all(db)
    (mail,) = written(db, "status_update")
    assert "5 days" in mail.reason


def test_old_steps_filled_in_later_are_not_news(db):
    row = ops.shipment(db, contact_email="sara@alnoor.example")
    shipments.complete_milestone(db, row, "departed", done_at=utcnow() - timedelta(days=12), actor=SYSTEM)
    db.commit()
    runner.run_all(db)
    assert written(db, "status_update") == []


def test_off_means_off(db):
    agent_config.save(db, "customer_updates", mode_="off")
    row = ops.shipment(db, contact_email="sara@alnoor.example")
    shipments.complete_milestone(db, row, "departed", actor=SYSTEM)
    db.commit()
    runner.run_all(db)
    assert written(db, "status_update") == []
