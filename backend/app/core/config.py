"""Runtime configuration. Everything here comes from the environment.

Things a user changes from the UI (mailbox, company profile, agent modes) live in
the database instead; see app/domain/settings_store.py.
"""

from functools import lru_cache
from typing import Literal, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    app_name: str = "Purser"
    app_env: str = "development"
    # Public address of the frontend; used in links sent to vendors and customers.
    public_app_url: str = "http://localhost:5173"
    # Comma-separated list of allowed browser origins. Empty means PUBLIC_APP_URL only.
    cors_origins: str = ""

    # Database: either a full URL, or the individual parts. SQLite when neither is set.
    database_url: Optional[str] = None
    database_host: Optional[str] = None
    database_port: int = 5432
    database_name: str = "emailvendor"
    database_user: str = ""
    database_password: str = ""

    # Signs logins and file links. Generated once and stored in the database when unset.
    jwt_secret_key: Optional[str] = None
    session_hours: int = 24 * 7

    # Creates the first owner on an empty install. Otherwise the app shows a setup screen.
    admin_email: Optional[str] = None
    admin_password: Optional[str] = None

    # AI. Without a key the app still works, using rules instead of a model.
    openai_api_key: Optional[str] = None
    openai_base_url: Optional[str] = None
    ai_model: str = "gpt-4o-mini"
    ai_timeout_seconds: float = 45
    # Writes out voice messages from WhatsApp. Empty: they stay a file to listen to.
    ai_transcribe_model: str = "gpt-4o-mini-transcribe"

    # Mailbox defaults. Values saved in the UI win over these.
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    imap_server: str = "imap.gmail.com"
    imap_port: int = 993
    email_address: Optional[str] = None
    email_password: Optional[str] = None
    # "smtp" sends for real. "console" only records the message: use it for demos.
    mail_transport: Literal["smtp", "console"] = "smtp"

    # Lets people connect a Microsoft 365 or Outlook.com mailbox by signing in. From an app registration at
    # entra.microsoft.com, see docs/CONNECTING.md. "common" takes any company and private accounts.
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant: str = "common"

    # The website. Off by default: opening sign-up lets anyone start a trial on this server.
    signup_enabled: bool = False
    # Shown on the website and in billing for "write to us".
    sales_email: str = ""
    # Shown on the website, as people should read it: "+44 20 7946 0000".
    sales_phone: str = ""
    # Mail from the platform itself (confirm your address, new password). Not a client's mailbox.
    system_email_from: str = ""
    system_smtp_server: str = ""
    system_smtp_port: int = 587
    system_smtp_user: str = ""
    system_smtp_password: str = ""
    # Card payment. Without the key plans can be seen but not bought.
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""

    # Connections to other systems may only go to public https addresses, so nobody can use this server to reach into
    # the network it runs in. Turn on only when every client is trusted and their TMS is inside that network.
    allow_private_connections: bool = False
    whatsapp_api_version: str = "v26.0"

    # Background worker: mail sync, outbox, agents.
    enable_worker: bool = True
    enable_email_monitoring: bool = True
    email_check_interval: int = 30
    max_emails_per_check: int = 50
    max_upload_mb: int = 15

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            # Some hosts still hand out the old scheme.
            return self.database_url.replace("postgres://", "postgresql://", 1)
        if self.database_host:
            from sqlalchemy.engine import URL

            return URL.create(
                "postgresql",
                username=self.database_user or None,
                password=self.database_password or None,
                host=self.database_host,
                port=self.database_port,
                database=self.database_name,
            ).render_as_string(hide_password=False)
        return "sqlite:///./app.db"

    @property
    def allowed_origins(self) -> list[str]:
        origins = [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]
        return origins or [self.public_app_url.rstrip("/")]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
