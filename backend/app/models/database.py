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