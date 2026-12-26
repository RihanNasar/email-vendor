"""Settings people change from the UI, stored in the database so every worker sees them."""

import base64
import hashlib
import secrets
from dataclasses import dataclass
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import tenancy
from app.core.config import settings as env
from app.core.db import utcnow
from app.domain.models import PlatformSetting, Setting, Workspace
from app.domain.schemas import CompanySettings

# Starting points so mixed-currency offers can be compared on day one. AED and SAR are pegged
# to the dollar; the rest move, and the settings screen asks the user to check them.
DEFAULT_USD_RATES = {"USD": 1.0, "AED": 0.2723, "SAR": 0.2667, "EUR": 1.10, "GBP": 1.28, "INR": 0.0118, "CNY": 0.14}

_secret_cache: dict[str, str] = {}


def get(db: Session, key: str, default: Any = None) -> Any:
    row = db.get(Setting, (tenancy.required(db), key))
    return default if row is None else row.value


def put(db: Session, key: str, value: Any) -> None:
    row = db.get(Setting, (tenancy.required(db), key))
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value
    db.flush()


def platform_get(db: Session, key: str) -> Any:
    row = db.get(PlatformSetting, key)
    return None if row is None else row.value


def platform_put(db: Session, key: str, value: Any) -> None:
    db.merge(PlatformSetting(key=key, value=value))
    db.flush()


def app_secret(db: Session) -> str:
    """JWT_SECRET_KEY if set. Otherwise a random one, created once and shared through the database."""
    if env.jwt_secret_key:
        return env.jwt_secret_key
    cache_key = str(db.get_bind().engine.url)
    if cache_key not in _secret_cache:
        value = platform_get(db, "app_secret")
        if value is None:
            try:
                with db.begin_nested():
                    value = secrets.token_urlsafe(48)
                    db.add(PlatformSetting(key="app_secret", value=value))
            except IntegrityError:  # another worker created it a moment earlier
                value = platform_get(db, "app_secret")
            db.commit()
        _secret_cache[cache_key] = value
    return _secret_cache[cache_key]


# --- Company profile ---


def company(db: Session) -> CompanySettings:
    saved = get(db, "company") or {}
    result = CompanySettings(**saved)
    if not result.exchange_rates:
        base = DEFAULT_USD_RATES.get(result.base_currency)
        if base:
            result.exchange_rates = {
                c: round(rate / base, 6) for c, rate in DEFAULT_USD_RATES.items() if c != result.base_currency
            }
    return result


def save_company(db: Session, value: CompanySettings) -> None:
    put(db, "company", value.model_dump(mode="json"))


def convert(company_: CompanySettings, amount: Optional[float], source: str, target: str) -> Optional[float]:
    """None when a rate is missing. Never guesses: a wrong total is worse than no total."""
    if amount is None:
        return None
    if source == target:
        return round(amount, 2)
    rates = {**company_.exchange_rates, company_.base_currency: 1.0}
    if source not in rates or target not in rates:
        return None
    return round(amount * rates[source] / rates[target], 2)


# --- Mailbox ---


@dataclass
class Mailbox:
    email_address: str
    password: str
    imap_server: str
    imap_port: int
    smtp_server: str
    smtp_port: int
    # password|microsoft. With Microsoft a person signed in there, and token is what we got for it.
    provider: str = "password"
    token: str = ""
    signed_in_as: str = ""
    signed_in_at: str = ""
    workspace_id: int = 0

    @property
    def microsoft(self) -> bool:
        return self.provider == "microsoft"

    @property
    def connected(self) -> bool:
        return bool(self.email_address and (self.token if self.microsoft else self.password))

    @property
    def shared(self) -> bool:
        """An address several people read, opened by one of them."""
        return self.microsoft and self.signed_in_as.lower() != self.email_address.lower()

    @property
    def source(self) -> list[str]:
        """Which mailbox we were reading. Another one starts from the beginning."""
        return [self.email_address, "microsoft" if self.microsoft else self.imap_server]

    @property
    def identity(self) -> tuple:
        """Changes when somebody changes the settings, not when a token is renewed."""
        if self.microsoft:
            return (*self.source, self.signed_in_at)
        return (*self.source, self.imap_port, self.password)


def _fernet(db: Session) -> Fernet:
    digest = hashlib.sha256(b"mailbox:" + app_secret(db).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(db: Session, plain: str) -> str:
    return _fernet(db).encrypt(plain.encode()).decode()


def decrypt(db: Session, hidden: Optional[str]) -> Optional[str]:
    """None when the secret key of this installation changed: then it has to be filled in again."""
    try:
        return _fernet(db).decrypt(hidden.encode()).decode() if hidden else None
    except InvalidToken:
        return None


def mailbox(db: Session) -> Mailbox:
    saved = get(db, "mailbox") or {}
    # The mailbox in the environment belongs to the first workspace. Any other one would read somebody else's mail.
    first = db.scalar(select(func.min(Workspace.id))) == tenancy.required(db)
    default_address, password = (env.email_address or "", env.email_password or "") if first else ("", "")
    provider, token = saved.get("provider") or "password", ""
    if provider == "microsoft":
        password, kept = "", get(db, "mailbox_token") or {}
        if kept.get("signed_in_at") == saved.get("signed_in_at"):
            token = decrypt(db, kept.get("token_encrypted")) or ""
    elif saved.get("password_encrypted"):
        password = decrypt(db, saved["password_encrypted"]) or ""
    return Mailbox(
        email_address=saved.get("email_address") or default_address,
        password=password,
        imap_server=saved.get("imap_server") or env.imap_server,
        imap_port=saved.get("imap_port") or env.imap_port,
        smtp_server=saved.get("smtp_server") or env.smtp_server,
        smtp_port=saved.get("smtp_port") or env.smtp_port,
        provider=provider,
        token=token,
        signed_in_as=saved.get("signed_in_as") or "",
        signed_in_at=saved.get("signed_in_at") or "",
        workspace_id=tenancy.required(db),
    )


def save_mailbox(db: Session, *, password: Optional[str], **values: Any) -> None:
    saved = dict(get(db, "mailbox") or {})
    saved.update(values, provider="password")
    put(db, "mailbox_token", {})
    if password:
        # Google shows app passwords in groups of four; the spaces are not part of it.
        saved["password_encrypted"] = encrypt(
            db, password.replace(" ", "") if "gmail" in values.get("smtp_server", "") else password
        )
    put(db, "mailbox", saved)


def save_microsoft_mailbox(db: Session, *, email_address: str, signed_in_as: str, token: str) -> None:
    """In place of whatever was there, password included."""
    signed_in_at = utcnow().isoformat()
    box = {"provider": "microsoft", "email_address": email_address, "signed_in_as": signed_in_as}
    put(db, "mailbox", {**box, "signed_in_at": signed_in_at})
    put(db, "mailbox_token", {"signed_in_at": signed_in_at, "token_encrypted": encrypt(db, token)})


def save_token(db: Session, token: str, *, signed_in_at: str) -> None:
    """A renewed one. Not if somebody signed in anew in the meantime."""
    if (get(db, "mailbox_token") or {}).get("signed_in_at") == signed_in_at:
        put(db, "mailbox_token", {"signed_in_at": signed_in_at, "token_encrypted": encrypt(db, token)})
