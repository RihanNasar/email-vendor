import pytest

from app.automation import config as agent_config
from app.automation import runner
from app.domain import models as m
from app.domain.events import SYSTEM
from app.mail import sender
from app.services import disruptions, portal, shipments
from tests import ops
from tests.mail_servers import make_mail
from tests.ops import days
from tests.test_mail import drafts, own_mailbox, take_in  # noqa: F401

API = "/api/v1"


@pytest.mark.parametrize(
    "text, kind",
    [
        ("Unfortunately our driver is sick today, pickup will be tomorrow.", "driver"),
        ("We have no driver available before Monday.", "driver"),
        ("The truck broke down near Salwa.", "vehicle"),
        ("The King Fahd highway is closed after an accident.", "road"),
        ("Pickup is delayed because of heavy rain in Jeddah.", "weather"),
        ("Please note your container was rolled to the next vessel.", "missed_departure"),
        ("Blank sailing week 14, new ETD 9 April.", "missed_departure"),
        ("We could not pick up the cargo, warehouse was shut.", "missed_pickup"),
        ("Goods were not ready at the shipper.", "missed_pickup"),
        ("Customs are holding the container for inspection.", "customs"),
        ("Berth 4 terminal is congested, two days waiting.", "port"),
        ("Two pallets were damaged in handling.", "damage"),
        # Not trouble:
        ("The road has been reopened, truck is moving.", None),
        ("If the driver is sick we will send another one.", None),
        ("Delivered this morning with no damage to the cartons.", None),
        ("Rates are valid subject to port congestion surcharge, see our terms.", None),
        ("Driver: Ahmed, truck 4471 RUH, arriving 10:00.", None),
        ("Please add 4 pallets.", None),  # only a customer adds cargo
        ("Customs cleared, container released.", None),
    ],
)
def test_what_vendors_write(text, kind):
    found = disruptions.find(f"Hello Noor,\n\n{text}\n\nRegards\nSam")
    assert (found and found[0]) == kind, found


@pytest.mark.parametrize(
    "text, hit",
    [
        ("Can you add 4 more pallets to this one?", True),
        ("We have an extra 3 cbm for this shipment.", True),
        ("There are 2 additional cartons ready.", True),
        ("The driver was sick.", False),
        ("Please send the B/L, 4 pallets as agreed.", False),
        ("Please add me to the mailing list.", False),
    ],
)
def test_what_customers_write(text, hit):
    found = disruptions.find(text, from_customer=True)
    assert bool(found) == hit and (not hit or found[0] == "late_addition")


def trucker(db, company="Desert Haul", **kw):
    kw = {"kind": "trucker", "modes": ["road"], "contact_name": "Khalid", **kw}
    return ops.partner(db, company, **kw)


def road(db, who, **kw):
    kw = {
        "mode": "road",
        "origin": "Jebel Ali",
        "origin_country": "United Arab Emirates",
        "destination": "Riyadh",
        "etd": days(1),
        "eta": days(3),
        **kw,
    }
    return ops.shipment(
        db, partner=who, customer=ops.customer(db), commodity="Tiles for Al Noor Trading", weight_kg=12000, **kw
    )


def mail_from(who, text, subject):
    return make_mail(sender=f"X <{who}>", subject=subject, text=text)


def test_from_a_mail_to_the_front_of_the_list(client, db):
    who = trucker(db)
    job = road(db, who)
    thread = take_in(
        db,
        mail_from(who.email, "Dear Noor,\n\nOur driver is sick, we cannot load tomorrow.\n\nKhalid", f"Job {job.ref}"),
    )
    db.expire_all()
    job = shipments.get(db, job.id)
    assert (
        job.exception == "No driver: “Our driver is sick, we cannot load tomorrow.”" and job.exception_kind == "driver"
    )
    assert thread.shipment_id == job.id
    item = next(i for i in client.get(f"{API}/desk").json()["items"] if i["key"] == f"shipment-{job.id}")
    assert item["title"] == f"Problem on {job.ref}" and "driver is sick" in item["detail"]


def test_who_may_report(db):
    who = trucker(db)
    job = road(db, who)
    trucker(db, "Other Trucks", email="ops@other.example")
    for sender_ in ("ops@other.example", "someone@stranger.example"):
        take_in(db, mail_from(sender_, "The truck broke down.", f"Job {job.ref}"))
    assert shipments.get(db, job.id).exception is None
    agent_config.save(db, "disruption_watch", mode_="off")
    db.commit()
    take_in(db, mail_from(who.email, "The truck broke down.", f"Job {job.ref}"))
    db.expire_all()
    assert shipments.get(db, job.id).exception is None


def test_late_cargo_goes_to_the_vendor_with_a_question(client, db):
    who = trucker(db)
    job = road(db, who)
    take_in(
        db, mail_from("sara@alnoor.example", "Hi, can you add 4 more pallets of tiles, same address?", f"{job.ref}")
    )
    db.expire_all()
    out = client.get(f"{API}/shipments/{job.id}").json()
    assert out["exception_kind"] == "late_addition" and out["can_ask_vendor"]
    drafted = client.post(f"{API}/shipments/{job.id}/ask-vendor").json()
    assert drafted["status"] == "pending" and drafted["to_emails"] == [who.email]
    assert "4 more pallets" in drafted["body"] and "costs extra" in drafted["body"]
    assert client.post(f"{API}/shipments/{job.id}/ask-vendor").json()["id"] == drafted["id"]
    # Once it is moving nothing can be added.
    moving = road(db, who)
    shipments.complete_milestone(db, moving, "departed", actor=SYSTEM)
    db.commit()
    assert disruptions.from_mail(db, moving, "add 4 more pallets", from_customer=True, actor=SYSTEM) is None


def test_a_second_problem_does_not_hide_the_first(db):
    who = trucker(db)
    job = road(db, who)
    disruptions.mark(db, job, "driver", "sick", SYSTEM)
    disruptions.mark(db, job, "road", "closed", SYSTEM)
    assert job.exception == "No driver: sick"
    assert db.query(m.Event).filter_by(verb="reported").one().text == "Also reported. Road closed or blocked: closed"
    shipments.update(db, job, {"exception": None}, SYSTEM)
    assert job.exception_kind is None


def test_somebody_else_for_the_job(client, db):
    who = trucker(db)
    good = trucker(db, "Oasis Trucks", lanes=[{"origin": "Jebel Ali", "destination": "Riyadh"}])
    ops.partner(db, "Ocean Line", modes=["sea"])
    job = road(db, who, cost_lines=[{"label": "Freight", "amount": 6100}], cost_total=6100)
    disruptions.mark(db, job, "vehicle", "", SYSTEM)
    db.commit()
    url = f"{API}/shipments/{job.id}/replacements"
    assert [x["partner"]["company"] for x in client.get(url).json()] == ["Oasis Trucks"]
    (draft,) = client.post(url, json={"partner_ids": [good.id], "note": "Loading dock closes at 18:00."}).json()
    assert draft["status"] == "pending" and draft["kind"] == "replacement_request"
    body = draft["body"]
    assert "Jebel Ali" in body and "12,000 kg" in body and "18:00" in body and "before we have confirmed" in body
    for secret in ("Al Noor", "sara@", "Desert Haul", "6100", "6,100"):
        assert secret not in body, secret
    assert client.get(url).json()[0]["already_asked"]
    assert client.post(url, json={"partner_ids": [who.id]}).status_code == 400


def test_the_vendor_reports_it_on_their_own_page(anon, db):
    who, other = trucker(db), trucker(db, "Other Trucks")
    job = road(db, who)
    url = f"{API}/public/hub/{who.portal_token}/problem"
    body = {"shipment_id": job.id, "kind": "road", "note": "Border closed until Sunday", "new_date": str(days(4))}
    out = anon.post(url, json=body)
    assert out.status_code == 200, out.text
    assert out.json()["jobs"][0]["problem"] == "Road closed or blocked: Border closed until Sunday"
    db.expire_all()
    job = shipments.get(db, job.id)
    assert job.exception_kind == "road" and shipments.next_milestone(job).planned_on == days(4)
    assert anon.post(f"{API}/public/hub/{other.portal_token}/problem", json=body).status_code == 404
    assert anon.post(url, json=body | {"kind": "late_addition"}).status_code == 422
    assert anon.post(url, json=body | {"note": "Pay to IBAN SA0380000000608010167519"}).status_code == 400
    # What we wrote ourselves is not for them.
    shipments.update(db, job, {"exception": "Vendor is hopeless, move the job"}, SYSTEM)
    db.commit()
    assert "hopeless" not in portal.hub(db, who).model_dump_json()


def test_chasing_the_vendor(db):
    who = trucker(db)
    job = road(db, who, etd=days(-4), eta=days(2))
    runner.run_all(db)
    (item,) = drafts(db, author="vendor_chaser")
    assert item.kind == "vendor_request" and item.status == "pending" and "was planned for" in item.reason
    assert f"/p/hub/{who.portal_token}" in item.body and "Al Noor" not in item.body
    runner.run_all(db)
    assert len(drafts(db, author="vendor_chaser")) == 1
    # They answer on their page: the question makes no sense any more.
    for code in ("booked", "picked_up", "departed"):
        shipments.complete_milestone(db, job, code, actor=SYSTEM)
    db.commit()
    assert sender.overtaken(db, item) == "They have sent what was missing"


def test_the_proof_of_delivery_is_asked_for_after_delivery(db):
    who = trucker(db)
    job = road(db, who, etd=days(-9), eta=days(-5))
    for code, ago in (("booked", -10), ("picked_up", -9), ("departed", -9), ("arrived", -5), ("delivered", -4)):
        shipments.complete_milestone(db, job, code, done_at=ops.at(ago), actor=SYSTEM)
    db.commit()
    runner.run_all(db)
    (item,) = drafts(db, author="vendor_chaser")
    assert "Proof of delivery" in item.body and item.reason == "no proof of delivery"


def test_while_a_problem_is_open_nobody_is_chased(db):
    who = trucker(db)
    job = road(db, who, etd=days(-4))
    disruptions.mark(db, job, "road", "closed", SYSTEM)
    db.commit()
    runner.run_all(db)
    assert not drafts(db, author="vendor_chaser")
