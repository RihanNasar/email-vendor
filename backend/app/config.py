from pydantic_settings import BaseSettings
from typing import List, Optional
import os


class Settings(BaseSettings):
    # App Configuration
    app_name: str = "Email Vendor Agent"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    debug: bool = True
    
    # Database Configuration
    # We explicitly allow None here so we can construct it or fail gracefully later
    database_url: Optional[str] = None
    database_host: str = "localhost"
    database_port: int = 5432
    database_name: str = "emailvendor"
    database_user: str = "user"
    database_password: str = "password"
    
    # Email Service Configuration
    email_service_type: str = "smtp"  # Options: "outlook", "gmail", "smtp"
    
    # Microsoft Outlook API
    outlook_client_id: str = ""
    outlook_client_secret: str = ""
    outlook_tenant_id: str = "common"  # Use 'common' for personal accounts
    outlook_redirect_uri: str = "http://localhost:8000/auth/callback"
    outlook_scopes: str = "https://graph.microsoft.com/Mail.Read,https://graph.microsoft.com/Mail.Send,https://graph.microsoft.com/Mail.ReadWrite"
    
    # SMTP/IMAP Configuration
    # We default these to Gmail, but they can be overwritten
    smtp_server: str = "smtp.gmail.com"
    smtp_port: int = 587
    imap_server: str = "imap.gmail.com"
    imap_port: int = 993
    
    # Credentials (Optional for startup)
    # This prevents the app from crashing if env vars aren't set immediately
    email_address: Optional[str] = None
    email_password: Optional[str] = None
    
    email_use_ssl: bool = True
    
    # Personal/Company Information
    user_name: Optional[str] = None
    user_position: Optional[str] = None
    company_name: Optional[str] = None
    
    # OpenAI (Optional for startup)
    openai_api_key: Optional[str] = None
    
    # -----------------------------------------------------------------
    # EMAIL MONITORING CONFIGURATION
    # -----------------------------------------------------------------
    # CRITICAL: This flag is required by app/main.py to start the background loop
    enable_email_monitoring: bool = True 
    
    # Set to 10 seconds as requested
    email_check_interval: int = 10  
    max_emails_per_check: int = 50
    
    @property
    def outlook_scopes_list(self) -> List[str]:
        return self.outlook_scopes.split(",")
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        # 'ignore' prevents crashing if there are old/unused variables in your .env file
        extra = "ignore"


settings = Settings()


def get_db_url() -> str:
    """Get the database URL for SQLAlchemy/Alembic"""
    if settings.database_url:
        return settings.database_url
    # Default to SQLite for development
    return "sqlite:///./app.db"