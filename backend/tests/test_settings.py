from app.core import security
from app.domain import settings_store
from app.domain.models import Setting

BOX = {
    "email_address": "ops@example.com", "password": "mailbox secret", "imap_server": "imap.example.com",
    "imap_port": 993, "smtp_server": "smtp.example.com", "smtp_port": 587,
}  # fmt: skip


def test_mailbox_password_never_leaves(client, db):
    saved = client.put("/api/v1/settings/mailbox", json=BOX)
    assert saved.status_code == 200, saved.text
    assert saved.json()["has_password"] is True
    for path in ("/settings/mailbox", "/me", "/settings/company"):
        assert "mailbox secret" not in client.get(f"/api/v1{path}").text
    assert all("mailbox secret" not in str(row.value) for row in db.query(Setting))
    assert settings_store.mailbox(db).password == "mailbox secret"


def test_saved_password_is_not_sent_to_a_new_server(client):
    client.put("/api/v1/settings/mailbox", json=BOX)
    keep = BOX | {"password": None}
    assert client.put("/api/v1/settings/mailbox", json=keep).status_code == 200
    stolen = keep | {"imap_server": "imap.attacker.example"}
    assert client.post("/api/v1/settings/mailbox/test", json=stolen).status_code == 400
    assert client.put("/api/v1/settings/mailbox", json=stolen).status_code == 400


def test_company_settings_round_trip(client):
    company = client.get("/api/v1/settings/company").json()
    company |= {"company_name": "Acme", "base_currency": "USD", "exchange_rates": {"USD": 1, "SAR": 3.75}}
    saved = client.put("/api/v1/settings/company", json=company).json()
    assert saved["exchange_rates"] == {"SAR": 3.75}
    assert saved["exchange_rates_checked_on"]


def test_labels_and_templates(client):
    label = client.post("/api/v1/labels", json={"name": "VIP", "description": "", "keywords": [], "color": "#112233"})
    assert label.status_code == 200, label.text
    assert (
        client.post(
            "/api/v1/labels", json={"name": "vip", "description": "", "keywords": [], "color": "#112233"}
        ).status_code
        == 409
    )
    assert client.delete(f"/api/v1/labels/{label.json()['id']}").status_code == 200
    template = client.post("/api/v1/templates", json={"name": "Thanks", "body": "Thank you"}).json()
    client.put(f"/api/v1/templates/{template['id']}", json={"name": "Thanks", "body": "Many thanks"})
    assert client.get("/api/v1/templates").json()[0]["body"] == "Many thanks"


def test_file_links_are_signed_and_expire(client, anon, db):
    up = client.post("/api/v1/files", files={"file": ("list.txt", b"hello", "text/plain")})
    assert up.status_code == 200, up.text
    url = up.json()["url"]
    got = anon.get(url)
    assert got.content == b"hello"
    assert got.headers["x-content-type-options"] == "nosniff"
    file_id = up.json()["id"]
    assert anon.get(url.replace(f"/files/{file_id}", f"/files/{file_id + 1}")).status_code == 403
    assert anon.get(url[:-1] + ("0" if url[-1] != "0" else "1")).status_code == 403
    assert anon.get(f"/api/v1/files/{file_id}").status_code == 422
    assert not security.check_file_link(
        db, file_id, 1, security._file_signature(settings_store.app_secret(db), file_id, 1)
    )


def test_uploaded_html_is_not_run_on_our_address(client, anon):
    up = client.post("/api/v1/files", files={"file": ("x.html", b"<script>alert(1)</script>", "text/html")})
    if up.status_code == 200:
        got = anon.get(up.json()["url"])
        assert "attachment" in got.headers["content-disposition"] or "sandbox" in got.headers.get(
            "content-security-policy", ""
        )


def test_upload_name_cannot_break_headers(client, anon):
    up = client.post("/api/v1/files", files={"file": ('a"b\u00e9 \u0641.pdf', b"%PDF-1.4", "application/pdf")})
    assert up.status_code == 200, up.text
    assert anon.get(up.json()["url"]).status_code == 200


def test_the_test_database_enforces_foreign_keys(db):
    """Emptying the tables between tests switches this off for a moment."""
    from sqlalchemy import text

    if db.get_bind().dialect.name == "sqlite":
        assert db.execute(text("PRAGMA foreign_keys")).scalar() == 1
