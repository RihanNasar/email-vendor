"""Company profile, mailbox, labels, reply templates and uploads."""

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings as env
from app.core.db import get_db, utcnow
from app.core.security import RateLimiter, allowed, check_file_link, current_user
from app.domain import schemas as s
from app.domain import settings_store
from app.domain.events import Actor, record
from app.domain.models import File as FileRow
from app.domain.models import Label, Template, User
from app.mail import microsoft
from app.services import files, links

router = APIRouter()
sign_in_limiter = RateLimiter(limit=20, seconds=600)


@router.get("/settings/company", response_model=s.CompanySettings)
def get_company(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return settings_store.company(db)


@router.put("/settings/company", response_model=s.CompanySettings)
def save_company(body: s.CompanySettings, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    before = settings_store.company(db)
    body.exchange_rates.pop(body.base_currency, None)
    if body.exchange_rates != before.exchange_rates:
        body.exchange_rates_checked_on = utcnow().date()
    settings_store.save_company(db, body)
    record(db, "workspace", 0, "settings", "Changed company settings", Actor.user(user))
    db.commit()
    return settings_store.company(db)


@router.get("/settings/mailbox", response_model=s.MailboxOut)
def get_mailbox(user: User = Depends(current_user), db: Session = Depends(get_db)):
    box = settings_store.mailbox(db)
    status = settings_store.get(db, "mailbox_status") or {}
    return s.MailboxOut(
        connected=box.connected,
        email_address=box.email_address,
        imap_server=box.imap_server,
        imap_port=box.imap_port,
        smtp_server=box.smtp_server,
        smtp_port=box.smtp_port,
        has_password=bool(box.password),
        provider=box.provider,
        signed_in_as=box.signed_in_as or None,
        microsoft_available=microsoft.available(),
        transport=env.mail_transport,
        last_sync_at=status.get("last_sync_at"),
        last_error=status.get("last_error"),
    )


def _with_saved_password(db: Session, body: s.MailboxIn) -> settings_store.Mailbox:
    saved = settings_store.mailbox(db)
    password = body.password or ""
    if not password:
        # Reusing the saved password against a different server would hand it to whoever runs that server.
        same_target = (saved.email_address.lower(), saved.imap_server, saved.smtp_server) == (
            body.email_address.lower(),
            body.imap_server,
            body.smtp_server,
        )
        if not same_target:
            raise HTTPException(400, "Enter the password again when you change the address or server")
        if saved.microsoft:
            raise HTTPException(400, "Enter the password")
        password = saved.password
    if "gmail" in body.smtp_server:
        password = password.replace(" ", "")
    return settings_store.Mailbox(
        body.email_address, password, body.imap_server, body.imap_port, body.smtp_server, body.smtp_port
    )


@router.post("/settings/mailbox/test", response_model=s.MailboxTest)
def test_mailbox(body: s.MailboxIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    from app.mail.transport import test_connection

    ok, message = test_connection(_with_saved_password(db, body))
    return s.MailboxTest(ok=ok, message=message)


@router.put("/settings/mailbox", response_model=s.MailboxOut)
def save_mailbox(body: s.MailboxIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    _with_saved_password(db, body)
    settings_store.save_mailbox(db, **body.model_dump(exclude={"password"}), password=body.password)
    settings_store.put(db, "mailbox_status", {})
    record(db, "workspace", 0, "settings", f"Connected mailbox {body.email_address}", Actor.user(user))
    db.commit()
    return get_mailbox(user, db)


@router.post("/settings/mailbox/microsoft/start", response_model=s.MicrosoftStart)
def start_microsoft(body: s.MicrosoftStartIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    sign_in_limiter.check(str(user.id))
    if not microsoft.available():
        raise HTTPException(409, "Signing in with Microsoft is not set up on this server yet")
    url = microsoft.start(db, user.id, body.shared_address)
    db.commit()
    return s.MicrosoftStart(url=url, approval_url=microsoft.approval_url(bool(body.shared_address)))


@router.post("/settings/mailbox/microsoft/finish", response_model=s.MailboxOut)
def finish_microsoft(body: s.MicrosoftFinishIn, user: User = Depends(allowed("manage")), db: Session = Depends(get_db)):
    """The browser brings back what Microsoft gave it. Only the person who started it can finish it."""
    sign_in_limiter.check(str(user.id))
    if not microsoft.available():
        raise HTTPException(409, "Signing in with Microsoft is not set up on this server yet")
    try:
        found = microsoft.finish(db, user.id, body.code, body.state)
    except microsoft.Problem as exc:
        raise HTTPException(400, str(exc)) from exc
    settings_store.save_microsoft_mailbox(db, **found)
    settings_store.put(db, "mailbox_status", {})
    record(db, "workspace", 0, "settings", f"Connected mailbox {found['email_address']}", Actor.user(user))
    db.commit()
    return get_mailbox(user, db)


# --- Labels ---


@router.get("/labels", response_model=list[s.LabelOut])
def list_labels(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Label).order_by(Label.name)).all()


def _unique_name(db: Session, model, name: str, exclude: Optional[int] = None) -> None:
    clash = db.scalar(select(model.id).where(func.lower(model.name) == name.lower(), model.id != (exclude or 0)))
    if clash:
        raise HTTPException(409, f'"{name}" already exists')


@router.post("/labels", response_model=s.LabelOut)
def create_label(body: s.LabelIn, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    _unique_name(db, Label, body.name)
    label = Label(**body.model_dump())
    db.add(label)
    db.commit()
    return label


@router.put("/labels/{label_id}", response_model=s.LabelOut)
def update_label(label_id: int, body: s.LabelIn, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    label = db.get(Label, label_id)
    if label is None:
        raise HTTPException(404, "No such label")
    _unique_name(db, Label, body.name, label_id)
    for key, value in body.model_dump().items():
        setattr(label, key, value)
    db.commit()
    return label


@router.delete("/labels/{label_id}", response_model=s.Ok)
def delete_label(label_id: int, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    label = db.get(Label, label_id)
    if label:
        db.delete(label)
        db.commit()
    return s.Ok()


# --- Templates ---


@router.get("/templates", response_model=list[s.TemplateOut])
def list_templates(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return db.scalars(select(Template).order_by(Template.name)).all()


@router.post("/templates", response_model=s.TemplateOut)
def create_template(body: s.TemplateIn, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    _unique_name(db, Template, body.name)
    template = Template(**body.model_dump())
    db.add(template)
    db.commit()
    return template


@router.put("/templates/{template_id}", response_model=s.TemplateOut)
def update_template(
    template_id: int, body: s.TemplateIn, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)
):
    template = db.get(Template, template_id)
    if template is None:
        raise HTTPException(404, "No such template")
    _unique_name(db, Template, body.name, template_id)
    template.name, template.body = body.name, body.body
    db.commit()
    return template


@router.delete("/templates/{template_id}", response_model=s.Ok)
def delete_template(template_id: int, user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    template = db.get(Template, template_id)
    if template:
        db.delete(template)
        db.commit()
    return s.Ok()


# --- Files ---


@router.post("/files", response_model=s.FileOut)
def upload_file(file: UploadFile = File(), user: User = Depends(allowed("mail")), db: Session = Depends(get_db)):
    """For attaching to an email. Shipment documents go through /shipments/{id}/files."""
    row = files.store_upload(db, file, source="user")
    db.commit()
    return files.to_out(db, row)


@router.get("/files/{file_id}", response_class=Response)
def download_file(file_id: int, e: int, s: str, download: bool = False, db: Session = Depends(get_db)):
    """Opened through a signed link, so it needs no login header."""
    if not check_file_link(db, file_id, e, s):
        raise HTTPException(403, "This file link has expired. Reload the page to get a new one.")
    row = links.open_link(db, select(FileRow).where(FileRow.id == file_id))
    if row is None:
        raise HTTPException(404, "No such file")
    return files.response(db, row, download=download)
