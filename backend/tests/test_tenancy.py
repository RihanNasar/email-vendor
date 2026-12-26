"""Two client companies on one installation must never see or touch each other's data."""

import json
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import aliased

from app import demo
from app.core import tenancy
from app.core.db import Base, SessionLocal
from app.core.security import hash_password
from app.domain import models as m
from app.domain import settings_store
from app.domain.events import SYSTEM
from app.main import app
from app.services import connections, workspaces
from tests.conftest import WORKSPACE, make_user, sign_in

OWNED = [mapper.class_ for mapper in Base.registry.mappers if issubclass(mapper.class_, m.Owned)]


def other_company(db, name="Rival Freight"):
    workspace = m.Workspace(name=name)
    db.add(workspace)
    db.commit()
    return workspace.id


@pytest.fixture
def two(db):
    """A full company next to the rival, and the rival's owner signed in."""
    demo.build(db)
    db.commit()
    full = tenancy.required(db)
    rival = other_company(db)
    return full, sign_in(db, make_user(db, "owner", "rival@example.com", rival), rival)


def test_everything_that_belongs_to_a_client_is_marked_as_such():
    shared = {"Workspace", "Membership", "User", "PlatformSetting", "Lease"}
    assert {mapper.class_.__name__ for mapper in Base.registry.mappers} - {c.__name__ for c in OWNED} == shared


def test_the_rival_finds_nothing_through_any_route(two, db):
    full, rival = two
    connections.create_key(db, "TMS", True, SYSTEM)
    db.add(m.File(filename="jobs.csv", data=b"Job No,From,To\nJ-1001,A,B\n", source="job_sheet"))
    db.commit()
    ids = {"ref": db.scalar(select(func.max(m.Shipment.ref)))}
    machine = TestClient(app)
    machine.headers["Authorization"] = (
        f"Bearer {rival.post('/api/v1/api-keys', json={'name': 'x', 'can_write': True}).json()['key']}"
    )
    for param, model in {
        "thread_id": m.Thread, "item_id": m.OutboxItem, "quote_id": m.Quote, "partner_id": m.Partner, "customer_id": m.Customer,
        "shipment_id": m.Shipment, "invoice_id": m.Invoice, "label_id": m.Label, "template_id": m.Template, "offer_id": m.Offer,
        "request_id": m.RateRequest, "milestone_id": m.Milestone, "slot_id": m.DocumentSlot, "document_id": m.DocumentSlot,
        "sheet_id": m.RateSheet, "connection_id": m.Connection, "key_id": m.ApiKey, "file_id": m.File, "bill_id": m.CustomerInvoice,
    }.items():  # fmt: skip
        # Someone else's id that the rival cannot own by accident: it has no rows at all.
        ids[param] = db.scalar(select(func.max(model.id)))
        assert ids[param], model
    with tenancy.everywhere(db):
        ids["user_id"] = db.scalar(select(m.User.id).where(m.User.login == demo.LOGIN))
    before = _fingerprint(db, full)

    tried = 0
    for path, methods in app.openapi()["paths"].items():
        params = re.findall(r"{(\w+)}", path)
        if not params or "/public/" in path or "/platform/" in path or path == "/api/v1/files/{file_id}":
            continue
        unknown = set(params) - set(ids) - {"key", "doc_type", "code"}
        assert not unknown, f"Teach this test about {unknown} in {path}"
        if params == ["key"]:
            continue
        url = re.sub(r"{(\w+)}", lambda p: str(ids.get(p[1], "booked")), path)
        for method, spec in methods.items():
            body = _example(spec)
            answer = (machine if "/system/" in path else rival).request(method, url, **body)
            # An event list may be empty; deleting something that is not there may be "ok". Nothing may come back.
            fine = answer.status_code in (400, 404, 409, 422) or answer.json() in (
                [],
                {"ok": True},
                {"items": [], "total": 0},
            )
            assert fine, f"{method} {url}: {answer.status_code} {answer.text[:300]}"
            tried += 1
    assert tried > 45
    assert _fingerprint(db, full) == before, "the rival changed something"


def _fingerprint(db, workspace_id):
    result = {}
    with SessionLocal() as fresh, tenancy.everywhere(fresh):
        for model in OWNED:
            rows = fresh.execute(select(model.__table__).where(model.__table__.c.workspace_id == workspace_id)).all()
            result[model.__name__] = sorted(str(r) for r in rows)
    return result


def _example(spec):
    """A body that gets past validation, so the request reaches the part that looks things up."""
    content = (spec.get("requestBody") or {}).get("content") or {}
    if "multipart/form-data" in content:
        return {"files": {"file": ("a.pdf", b"%PDF-1.4", "application/pdf")}, "data": {"doc_type": "packing_list"}}
    if not content:
        return {}
    schemas = app.openapi()["components"]["schemas"]

    def make(node, depth=0):
        if "$ref" in node:
            return make(schemas[node["$ref"].rsplit("/", 1)[-1]], depth)
        if "default" in node and node["default"] is not None:
            return node["default"]
        if "enum" in node:
            return node["enum"][0]
        if "const" in node:
            return node["const"]
        if "anyOf" in node:
            return make(node["anyOf"][0], depth + 1)
        kind = node.get("type")
        if kind == "object":
            wanted = node.get("required", [])
            return {k: make(v, depth + 1) for k, v in node.get("properties", {}).items() if k in wanted}
        if kind == "array":
            return [make(node["items"], depth + 1)] if node.get("minItems") else []
        if kind == "string":
            return {"date": "2030-01-01", "date-time": "2030-01-01T00:00:00Z"}.get(node.get("format"), "a@example.com")
        return {"integer": 1, "number": 1.0, "boolean": True}.get(kind)

    return {"json": make(content["application/json"]["schema"])}


def test_the_rivals_lists_and_answers_are_empty(two):
    _, rival = two
    text = ""
    for path in ("threads", "outbox", "quotes", "partners", "customers", "shipments", "invoices", "desk", "reports", "labels",
                 "templates", "agents/activity", "team", "me", "search?q=Najd", "search?q=S-1001", "settings/company", "settings/mailbox"):  # fmt: skip
        answer = rival.get(f"/api/v1/{path}")
        assert answer.status_code == 200, path
        text += answer.text
    for secret in ("Najd", "Gulf Line", "gulfline", "Noor", "Orchid", "S-10", "Q-10"):
        assert secret not in text, secret


def test_linking_to_someone_elses_records_is_refused(two, db):
    full, rival = two
    mine = rival.post("/api/v1/quotes", json={"origin": "A", "destination": "B"}).json()["id"]
    partner, customer = db.scalar(select(m.Partner.id)), db.scalar(select(m.Customer.id))
    noor = db.scalar(select(m.User.id).where(m.User.login == demo.LOGIN))
    for body in ({"customer_id": customer}, {"owner_id": noor}):
        assert rival.patch(f"/api/v1/quotes/{mine}", json=body).status_code in (400, 404, 422), body
    asked = rival.post(f"/api/v1/quotes/{mine}/rate-requests", json={"partner_ids": [partner]})
    assert asked.status_code in (400, 404, 409, 422), asked.text


def test_the_same_vendor_label_and_reference_can_exist_twice(client, db):
    rival_id = other_company(db)
    rival = sign_in(db, make_user(db, "owner", "rival@example.com", rival_id), rival_id)
    for c in (client, rival):
        assert (
            c.post(
                "/api/v1/partners", json={"company": "Gulf", "email": "rates@gulf.example", "kind": "carrier"}
            ).status_code
            == 200
        )
        assert (
            c.post(
                "/api/v1/labels", json={"name": "VIP", "description": "", "keywords": [], "color": "#112233"}
            ).status_code
            == 200
        )
        assert c.post("/api/v1/quotes", json={"origin": "A", "destination": "B"}).json()["ref"] == "Q-1001"


def test_a_query_without_a_workspace_fails_instead_of_showing_everything(db):
    db.add(m.Customer(name="Secret"))
    db.commit()
    with SessionLocal() as nobody:
        for query in (
            select(m.Customer), select(m.Customer.id), select(func.count(m.Customer.id)), select(aliased(m.Customer)),
            update(m.Customer).values(name="x"),
        ):  # fmt: skip
            with pytest.raises(tenancy.NoWorkspace):
                nobody.execute(query)
        with pytest.raises(tenancy.NoWorkspace):
            nobody.get(m.Customer, 1)
        nobody.add(m.Customer(name="Whose?"))
        with pytest.raises(tenancy.NoWorkspace):
            nobody.flush()


def test_every_shape_of_query_is_filtered(db):
    rival = other_company(db)
    db.add(m.Customer(name="Ours"))
    db.commit()
    with SessionLocal() as other:
        tenancy.use(other, rival)
        other.add(m.Customer(name="Theirs"))
        other.commit()
        c, a = m.Customer, aliased(m.Customer)
        assert other.scalars(select(c.name)).all() == ["Theirs"]
        assert other.scalars(select(a.name)).all() == ["Theirs"]
        assert other.scalar(select(func.count()).select_from(c)) == 1
        assert other.scalar(select(func.count()).select_from(select(c.id).subquery())) == 1
        assert other.scalar(select(select(func.count(c.id)).scalar_subquery())) == 1
        assert other.query(c).count() == 1
        assert other.scalars(select(m.Workspace.name).join(c, c.workspace_id == m.Workspace.id)).all() == [
            "Rival Freight"
        ]
        assert other.get(c, db.scalar(select(c.id))) is None
        assert other.execute(update(c).values(phone="1")).rowcount == 1
        # The same statement shape again for the first company: nothing may be remembered from the last run.
        assert db.scalars(select(c.name)).all() == ["Ours"]


def test_writing_into_another_workspace_is_refused(db):
    rival = other_company(db)
    db.add(m.Customer(name="Smuggled", workspace_id=rival))
    with pytest.raises(tenancy.NoWorkspace):
        db.flush()


def test_links_open_only_their_own_company_and_stop_when_it_is_switched_off(two, db, anon):
    full, _ = two
    token = db.scalar(select(m.Partner.portal_token))
    assert anon.get(f"/api/v1/public/hub/{token}").status_code == 200
    db.get(m.Workspace, full).active = False
    db.commit()
    assert anon.get(f"/api/v1/public/hub/{token}").status_code == 404
    login = anon.post("/api/v1/auth/login", json={"login": "owner@harbourline.example", "password": demo.PASSWORD})
    assert login.status_code == 200  # the other company carries on


def test_the_mailbox_in_the_environment_belongs_to_the_first_company_only(db, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "email_address", "ops@first.example")
    monkeypatch.setattr(settings, "email_password", "secret")
    rival = other_company(db)
    assert settings_store.mailbox(db).connected
    with SessionLocal() as other:
        tenancy.use(other, rival)
        assert not settings_store.mailbox(other).connected
        assert settings_store.mailbox(other).password == ""


# --- One login, several companies ---


def test_switching_company(client, db, owner):
    rival = other_company(db)
    assert client.post("/api/v1/auth/switch", json={"workspace_id": rival}).status_code == 404
    workspaces.add_person(db, rival, login=owner.login, name="ignored", password=None, role="accounts")
    db.commit()
    assert [w["role"] for w in client.get("/api/v1/me").json()["workspaces"]] == ["accounts", "owner"]
    client.headers["Authorization"] = (
        f"Bearer {client.post('/api/v1/auth/switch', json={'workspace_id': rival}).json()['token']}"
    )
    me = client.get("/api/v1/me").json()
    assert (me["workspace"]["name"], me["user"]["role"], me["user"]["name"]) == ("Rival Freight", "accounts", "Owner")
    assert client.post("/api/v1/quotes", json={}).status_code == 403
    # Signing in opens the company used last, also right after switching.
    owner.password_hash = hash_password("a long password")
    db.commit()
    body = {"login": owner.login, "password": "a long password"}
    for choice in (WORKSPACE, rival, WORKSPACE):
        client.post("/api/v1/auth/switch", json={"workspace_id": choice})
        token = client.post("/api/v1/auth/login", json=body).json()["token"]
        assert (
            client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).json()["workspace"]["id"] == choice
        )


def test_a_client_admin_cannot_take_over_a_login_shared_with_another_company(client, db, owner):
    rival = other_company(db)
    shared = make_user(db, "sales", "agency@example.com")
    workspaces.add_person(db, rival, login=shared.login, name="x", password=None, role="owner")
    db.commit()
    for body in ({"new_password": "a stolen password"}, {"name": "Changed"}):
        assert client.patch(f"/api/v1/team/{shared.id}", json=body).status_code == 409
    assert client.patch(f"/api/v1/team/{shared.id}", json={"active": False}).status_code == 200
    assert sign_in(db, shared).get("/api/v1/me").status_code == 401
    assert sign_in(db, shared, rival).get("/api/v1/me").status_code == 200


# --- Roles ---

CASES = {
    "admin": {"quotes", "partners", "labels", "settings/company", "team", "invoices"},
    "operator": {"quotes", "partners", "labels", "invoices"},
    "sales": {"quotes", "partners", "labels"},
    "operations": {"partners", "labels"},
    "accounts": {"labels", "invoices"},
    "viewer": set(),
}


@pytest.mark.parametrize("role", CASES)
def test_what_each_role_may_change(db, owner, role):
    c = sign_in(db, make_user(db, role, f"{role}@example.com"))
    company = c.get("/api/v1/settings/company").json()
    attempts = {
        "quotes": ("post", {"origin": "A", "destination": "B"}),
        "partners": ("post", {"company": "V", "email": "v@example.com", "kind": "carrier"}),
        "labels": ("post", {"name": "L", "description": "", "keywords": [], "color": "#112233"}),
        "settings/company": ("put", company),
        "team": ("post", {"login": "n@example.com", "name": "N", "password": "a first password", "role": "viewer"}),
        "invoices": ("post", {}),
    }
    allowed = {
        k for k, (method, body) in attempts.items() if c.request(method, f"/api/v1/{k}", json=body).status_code != 403
    }
    assert allowed == CASES[role]
    assert c.get("/api/v1/quotes").status_code == 200


def test_an_admin_cannot_make_or_change_owners(db, owner):
    admin = sign_in(db, make_user(db, "admin", "admin@example.com"))
    person = {"login": "n@example.com", "name": "N", "password": "a first password", "role": "owner"}
    assert admin.post("/api/v1/team", json=person).status_code == 403
    assert admin.patch(f"/api/v1/team/{owner.id}", json={"new_password": "a stolen password"}).status_code == 403


def test_mail_about_prices_needs_the_right_role(client, db, owner):
    ops = sign_in(db, make_user(db, "operations", "ops@example.com"))
    kinds = {"reply": 200, "quote": 403, "invoice_dispute": 403}
    for kind, expected in kinds.items():
        item = m.OutboxItem(
            status="pending", author="intake", kind=kind, title=kind, to_emails=["a@b.co"], subject="s", body="b"
        )
        db.add(item)
        db.commit()
        assert ops.post(f"/api/v1/outbox/{item.id}/approve").status_code == expected, kind
        if expected == 403:
            assert ops.post("/api/v1/outbox/approve", json={"ids": [item.id]}).json()["done"] == []
            assert ops.post(f"/api/v1/outbox/{item.id}/dismiss").status_code == 403


# --- The platform page ---

NEW = {
    "name": "New Client",
    "owner_name": "Mia",
    "owner_login": "mia@client.example",
    "owner_password": "a first password",
}


def test_only_the_platform_team_sees_clients(client, db, owner):
    for method, path in (("get", ""), ("post", ""), ("patch", "/1"), ("post", "/1/open")):
        assert client.request(method, f"/api/v1/platform/workspaces{path}", json=NEW).status_code == 403


def test_adding_a_client_and_helping_it(client, anon, db, owner):
    owner.platform_admin, owner_id = True, owner.id
    db.commit()
    made = client.post("/api/v1/platform/workspaces", json=NEW)
    assert made.status_code == 200, made.text
    assert made.json()["people"] == 1
    # The new owner gets an empty workspace and has to choose their own password.
    session = anon.post(
        "/api/v1/auth/login", json={"login": "mia@client.example", "password": "a first password"}
    ).json()
    assert session["user"]["must_change_password"] is True
    # Helping is view only, and the client can see that it happened.
    helper = client.post(f"/api/v1/platform/workspaces/{made.json()['id']}/open").json()["token"]
    anon.headers["Authorization"] = f"Bearer {helper}"
    me = anon.get("/api/v1/me").json()
    assert (me["support"], me["workspace"]["name"], me["permissions"]) == (True, "New Client", [])
    assert anon.post("/api/v1/quotes", json={}).status_code == 403
    assert anon.get("/api/v1/platform/workspaces").status_code == 403
    with SessionLocal() as theirs:
        tenancy.use(theirs, made.json()["id"])
        assert "support_opened" in theirs.scalars(select(m.Event.verb)).all()
    # Also for someone who has a role there themselves: a visit never changes anything.
    with SessionLocal() as theirs:
        tenancy.use(theirs, made.json()["id"])
        theirs.add(m.Membership(user_id=owner_id, workspace_id=made.json()["id"], role="admin"))
        theirs.commit()
    me = anon.get("/api/v1/me").json()
    assert (me["support"], me["user"]["role"], me["permissions"]) == (True, "viewer", [])
    assert anon.post("/api/v1/quotes", json={}).status_code == 403
    assert anon.put("/api/v1/auth/password", json={}).status_code in (403, 405)
    # Our own workspace got nothing from any of this.
    assert not [v for v in db.scalars(select(m.Event.verb)) if v in ("created", "support_opened")]


def test_switching_a_client_off_and_on(client, db, owner):
    owner.platform_admin = True
    db.commit()
    made = client.post("/api/v1/platform/workspaces", json=NEW).json()
    mia = db.scalar(select(m.User).where(m.User.login == "mia@client.example"))
    theirs = sign_in(db, mia, made["id"])
    assert theirs.get("/api/v1/me").status_code == 200
    client.patch(f"/api/v1/platform/workspaces/{made['id']}", json={"active": False})
    assert theirs.get("/api/v1/me").status_code == 401
    client.patch(f"/api/v1/platform/workspaces/{made['id']}", json={"active": True})
    assert theirs.get("/api/v1/me").status_code == 200
    assert client.patch(f"/api/v1/platform/workspaces/{WORKSPACE}", json={"active": False}).status_code == 409


def test_the_overview_counts_but_never_shows_content(two, db):
    full, _ = two
    db.scalar(select(m.User).where(m.User.login == demo.LOGIN)).platform_admin = True
    db.commit()
    noor = sign_in(db, db.scalar(select(m.User).where(m.User.login == demo.LOGIN)), full)
    rows = noor.get("/api/v1/platform/workspaces").json()
    mine = next(r for r in rows if r["id"] == full)
    assert mine["mails_30d"] > 5
    assert next(r for r in rows if r["name"] == "Rival Freight")["quotes_30d"] == 0
    assert "Najd" not in json.dumps(rows)
