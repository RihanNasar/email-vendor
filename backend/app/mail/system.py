"""Mail from the product itself: confirm your address, choose a new password. Never a client's mail, never their mailbox."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger(__name__)


def ready() -> bool:
    return pretend() or bool(settings.system_email_from and settings.system_smtp_server)


def pretend() -> bool:
    """On a developer's machine the link is shown instead of sent. Never in production."""
    return settings.mail_transport == "console" and settings.app_env != "production"


def send(to: str, subject: str, body: str) -> None:
    """Raises OSError or smtplib.SMTPException."""
    if pretend():
        log.info("System mail to %s: %s", to, subject)
        return
    mail = EmailMessage()
    mail["From"], mail["To"], mail["Subject"] = settings.system_email_from, to, subject
    mail["Auto-Submitted"] = "auto-generated"
    mail.set_content(body)
    port, context = settings.system_smtp_port, ssl.create_default_context()
    if port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(settings.system_smtp_server, port, timeout=15, context=context)
    else:
        server = smtplib.SMTP(settings.system_smtp_server, port, timeout=15)
    with server:
        if port != 465:
            server.starttls(context=context)
        if settings.system_smtp_user:
            server.login(settings.system_smtp_user, settings.system_smtp_password or "")
        server.send_message(mail)
