import pytest

from app.main import app
from tests.conftest import make_user, sign_in

OPEN = {
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/auth/status"),
    ("POST", "/api/v1/auth/setup"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/billing/webhook"),  # signed by Stripe instead
}


def routes():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


as_user = sign_in


def test_every_route_needs_a_login(anon, db, owner):
    """v1 left the mailbox password and 'delete everything' open to anyone. Never again."""
    checked = 0
    for method, path in routes():
        if (method, path) in OPEN or path.startswith("/api/v1/public/") or path == "/api/v1/files/{file_id}":
            continue
        url = path
        while "{" in url:
            url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
        response = anon.request(method, url)
        assert response.status_code == 401, f"{method} {path} answered {response.status_code} without a login"
        checked += 1
    assert checked > 60


def test_viewer_cannot_change_anything(db, owner):
    viewer = as_user(db, make_user(db, "viewer", "viewer@example.com"))
    assert viewer.get("/api/v1/me").status_code == 200
    for method, path in routes():
        if (
            method == "GET"
            or (method, path) in OPEN
            or path.startswith("/api/v1/public/")
            or path.endswith(("/auth/password", "/ask"))
        ):
            continue
        url = path
        while "{" in url:
            url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
        # Other systems come with a key of their own. A login, whatever its role, is no use there.
        refused = 401 if path.startswith("/api/v1/system/") else 403
        assert viewer.request(method, url, json={}).status_code == refused, f"{method} {path}"


def test_setup_runs_once(anon):
    assert anon.get("/api/v1/auth/status").json() == {"needs_setup": True}
    body = {"login": "Boss@Example.com", "name": "Boss", "password": "a long password", "company_name": "Acme Freight"}
    first = anon.post("/api/v1/auth/setup", json=body)
    assert first.status_code == 200
    assert first.json()["user"]["role"] == "owner"
    assert anon.post("/api/v1/auth/setup", json=body | {"login": "thief@example.com"}).status_code == 409
    assert anon.get("/api/v1/auth/status").json() == {"needs_setup": False}
    me = anon.get("/api/v1/me", headers={"Authorization": f"Bearer {first.json()['token']}"}).json()
    assert me["company"]["company_name"] == "Acme Freight"


def test_login_and_lockout(anon, owner):
    ok = anon.post("/api/v1/auth/login", json={"login": " OWNER@example.com", "password": "a good password"})
    assert ok.status_code == 200
    assert "password_hash" not in ok.text and "$2b$" not in ok.text
    codes = [
        anon.post("/api/v1/auth/login", json={"login": "owner@example.com", "password": "wrong"}).status_code
        for _ in range(12)
    ]
    assert codes[0] == 401
    assert codes[-1] == 429


def test_changing_the_password_signs_out_other_devices(client, db, owner):
    other = as_user(db, owner)
    wrong = {"current_password": "nope", "new_password": "another password"}
    assert client.post("/api/v1/auth/password", json=wrong).status_code == 400
    changed = client.post("/api/v1/auth/password", json=wrong | {"current_password": "a good password"})
    assert changed.status_code == 200
    assert other.get("/api/v1/me").status_code == 401
    client.headers["Authorization"] = f"Bearer {changed.json()['token']}"
    assert client.get("/api/v1/me").status_code == 200


def test_temporary_password_must_be_replaced_first(client, anon):
    member = {"login": "new@example.com", "name": "New", "role": "operator", "password": "temporary one"}
    assert client.post("/api/v1/team", json=member).status_code == 200
    token = anon.post("/api/v1/auth/login", json={"login": "new@example.com", "password": "temporary one"}).json()[
        "token"
    ]
    anon.headers["Authorization"] = f"Bearer {token}"
    assert anon.get("/api/v1/me").json()["user"]["must_change_password"] is True
    assert anon.get("/api/v1/team").status_code == 403
    done = anon.post(
        "/api/v1/auth/password", json={"current_password": "temporary one", "new_password": "my own password"}
    )
    anon.headers["Authorization"] = f"Bearer {done.json()['token']}"
    assert anon.get("/api/v1/team").status_code == 200


def test_team_rules(client, db, owner):
    assert client.patch(f"/api/v1/team/{owner.id}", json={"role": "operator"}).status_code == 409
    assert client.patch(f"/api/v1/team/{owner.id}", json={"active": False}).status_code == 409
    member = make_user(db, "operator", "m@example.com")
    theirs = as_user(db, member)
    assert theirs.patch(f"/api/v1/team/{member.id}", json={"role": "owner"}).status_code == 403
    assert client.patch(f"/api/v1/team/{member.id}", json={"active": False}).status_code == 200
    assert theirs.get("/api/v1/me").status_code == 401


@pytest.mark.parametrize("token", ["", "abc", "eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."])
def test_forged_tokens(anon, owner, token):
    assert anon.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401
