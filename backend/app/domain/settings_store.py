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

    @property
    def connected(self) -> bool:
        return bool(self.email_address and self.password)


def _fernet(db: Session) -> Fernet:
    digest = hashlib.sha256(b"mailbox:" + app_secret(db).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(db: Session, plain: str) -> str:
    return _fernet(db).encrypt(plain.encode()).decode()


def mailbox(db: Session) -> Mailbox:
    saved = get(db, "mailbox") or {}
    # The mailbox in the environment belongs to the first workspace. Any other one would read somebody else's mail.
    first = db.scalar(select(func.min(Workspace.id))) == tenancy.required(db)
    default_address, password = (env.email_address or "", env.email_password or "") if first else ("", "")
    if saved.get("password_encrypted"):
        try:
            password = _fernet(db).decrypt(saved["password_encrypted"].encode()).decode()
        except InvalidToken:  # the secret key changed: ask for the password again
            password = ""
    return Mailbox(
        email_address=saved.get("email_address") or default_address,
        password=password,
        imap_server=saved.get("imap_server") or env.imap_server,
        imap_port=saved.get("imap_port") or env.imap_port,
        smtp_server=saved.get("smtp_server") or env.smtp_server,
        smtp_port=saved.get("smtp_port") or env.smtp_port,
    )


def save_mailbox(db: Session, *, password: Optional[str], **values: Any) -> None:
    saved = dict(get(db, "mailbox") or {})
    saved.update(values)
    if password:
        # Google shows app passwords in groups of four; the spaces are not part of it.
        saved["password_encrypted"] = encrypt(
            db, password.replace(" ", "") if "gmail" in values.get("smtp_server", "") else password
        )
    put(db, "mailbox", saved)
