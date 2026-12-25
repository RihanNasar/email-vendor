"""The demo data has to stay in step with the services, and every screen has to open on it."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import demo
from app.domain.models import OutboxItem, Partner, Quote, Shipment
from app.main import app


@pytest.fixture
def signed_in(db):
    demo.build(db)
    db.commit()
    c = TestClient(app)
    token = c.post("/api/v1/auth/login", json={"login": demo.LOGIN, "password": demo.PASSWORD}).json()["token"]
    c.headers["Authorization"] = f"Bearer {token}"
    return c


def test_every_list_and_record_opens(signed_in, db):
    lists = "me desk reports threads outbox agents quotes partners customers shipments invoices labels templates team"
    for name in lists.split():
        assert signed_in.get(f"/api/v1/{name}").status_code == 200, name
    for model, path in ((Quote, "quotes"), (Partner, "partners"), (Shipment, "shipments")):
        for id_ in db.scalars(select(model.id)):
            assert signed_in.get(f"/api/v1/{path}/{id_}").status_code == 200, f"{path}/{id_}"


def test_nothing_in_the_demo_can_reach_a_real_mailbox(signed_in, db):
    items = db.scalars(select(OutboxItem)).all()
    assert items
    for item in items:
        assert item.status == "pending"
        assert all(a.endswith(".example") for a in item.to_emails)
