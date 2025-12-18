from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from app.config import settings

# 1. Determine Database URL
# If settings.database_url is None (not set in env), fallback to local SQLite
# This prevents the app from crashing on startup if variables aren't set yet.
db_url = settings.database_url
if not db_url:
    db_url = "sqlite:///./sql_app.db"

# 2. Configure Engine Arguments based on Database Type
# SQLite requires specific flags that break PostgreSQL, and vice versa.
connect_args = {}
engine_kwargs = {
    "pool_pre_ping": True,  # Critical for Cloud: Auto-reconnects if DB connection drops
}

if "sqlite" in db_url:
    # --- SQLite Specific Settings (Local Development) ---
    # "check_same_thread": False is REQUIRED for SQLite in FastAPI/Multi-threaded environments
    connect_args = {"check_same_thread": False}
else:
    # --- PostgreSQL / Production Settings ---
    # These settings improve performance under load but result in errors if used with SQLite
    engine_kwargs["pool_size"] = 10
    engine_kwargs["max_overflow"] = 20

# 3. Create Database Engine
engine = create_engine(
    db_url,
    connect_args=connect_args,
    **engine_kwargs
)

# 4. Create Session Factory
# This is the factory that generates new database sessions for each request
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 5. Create Base Class for Models
# All your database models (Email, ShipmentSession, etc.) will inherit from this
Base = declarative_base()

# 6. Dependency for FastAPI Routes
def get_db():
    """
    Dependency to provide a database session to a request.
    Closes the session automatically when the request finishes.
    Usage: async def my_route(db: Session = Depends(get_db)):
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# 7. Initialization Function
def init_db():
    """
    Creates tables if they don't exist.
    Called by app/main.py on startup.
    """
    Base.metadata.create_all(bind=engine)


def load_config_from_db():
    """
    Load configuration from database and update runtime settings.
    Called on startup to prioritize DB values over .env file.
    This ensures production uses DB as source of truth.
    """
    from app.models.models import SystemConfig
    
    db = SessionLocal()
    try:
        # Load email config from database
        db_config = db.query(SystemConfig).filter(SystemConfig.key == "email_config").first()
        
        if db_config and db_config.value:
            config_data = db_config.value
            print(f"[CONFIG] Loading configuration from database...", flush=True)
            
            # Update runtime settings with DB values (DB takes priority over .env)
            if config_data.get('smtp_server'):
                settings.smtp_server = config_data['smtp_server']
            if config_data.get('smtp_port'):
                settings.smtp_port = config_data['smtp_port']
            if config_data.get('imap_server'):
                settings.imap_server = config_data['imap_server']
            if config_data.get('imap_port'):
                settings.imap_port = config_data['imap_port']
            if config_data.get('email_address'):
                settings.email_address = config_data['email_address']
            if config_data.get('email_password'):
                settings.email_password = config_data['email_password']
            
            # Load personal information (these might not exist in old configs)
            settings.user_name = config_data.get('user_name')
            settings.user_position = config_data.get('user_position')
            settings.company_name = config_data.get('company_name')
            
            print(f"[CONFIG] ✅ Loaded from DB: user_name={settings.user_name}, position={settings.user_position}, company={settings.company_name}", flush=True)
        else:
            print(f"[CONFIG] ⚠️ No config found in database, using .env values", flush=True)
            
    except Exception as e:
        print(f"[CONFIG] ❌ Failed to load config from DB: {e}. Using .env values.", flush=True)
    finally:
        db.close()