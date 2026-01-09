from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import uvicorn

from app.config import settings
from app.models.database import init_db, SessionLocal
from app.api.endpoints import router
from app.api.auth import auth_router

# --- 1. DEFINE THE BACKGROUND MONITOR ---
async def run_email_monitor():
    """
    Background loop that checks for emails periodically.
    Interval is controlled by settings.email_check_interval (10s).
    """
    # Import Service here to avoid circular imports during app startup
    from app.services.email_service import EmailService
    
    print(f"📧 Email Monitor: Started (Checking every {settings.email_check_interval}s)", flush=True)
    
    while True:
        try:
            # Wait for the interval defined in config (10s)
            await asyncio.sleep(settings.email_check_interval)
            
            # Create a fresh DB session for this specific check cycle
            db = SessionLocal()
            try:
                email_service = EmailService(db)
                # This function processes new emails and handles its own errors internally
                email_service.process_new_emails(max_emails=settings.max_emails_per_check)
            finally:
                # CRITICAL: Always close the session to prevent connection leaks
                db.close()
                
        except asyncio.CancelledError:
            print("📧 Email Monitor: Stopping...", flush=True)
            break
        except Exception as e:
            # Catch unexpected crashes in the loop itself
            print(f"❌ Email Monitor Critical Error: {e}", flush=True)
            # Wait a bit before retrying to prevent rapid error loops
            await asyncio.sleep(10) 

# --- 2. DEFINE LIFESPAN (Startup/Shutdown Handler) ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- STARTUP PHASE ---
    print(f"🚀 {settings.app_name} starting up...", flush=True)
    
    # 1. Initialize Database Tables
    try:
        init_db()
        print("✅ Database initialized.", flush=True)
    except Exception as e:
        print(f"❌ Database initialization failed: {e}", flush=True)
    
    # 2. Load configuration from database (DB takes priority over .env in production)
    try:
        from app.models.database import load_config_from_db
        load_config_from_db()
    except Exception as e:
        print(f"⚠️ Failed to load config from DB: {e}. Using .env values.", flush=True)
    
    # 3. Start the background email monitor task (if enabled)
    monitor_task = None
    if settings.enable_email_monitoring:
        monitor_task = asyncio.create_task(run_email_monitor())
        print("✅ Background Monitor Task created.", flush=True)
    else:
        print("⚠️ Email Monitoring is DISABLED in settings.", flush=True)
    
    yield # The application runs and accepts requests while suspended here
    
    # --- SHUTDOWN PHASE ---
    print(f"🛑 {settings.app_name} shutting down...", flush=True)
    
    # Cancel the background task gracefully
    if monitor_task:
        monitor_task.cancel()
        try:
            await monitor_task
        except asyncio.CancelledError:
            pass
        print("✅ Background Monitor stopped.", flush=True)

# --- 3. CREATE APP ---
app = FastAPI(
    title=settings.app_name,
    description="Intelligent Email Agent for Logistics and Shipping Requests",
    version="1.0.0",
    debug=settings.debug,
    lifespan=lifespan
)

# --- 4. CORS CONFIGURATION (Safe Mode) ---
# We are using ["*"] which allows ALL connections. 
# This prevents 403 Forbidden errors from Vercel/Azure Static Apps.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 5. REGISTER ROUTES ---
# Import all routers
from app.api.jobs_routes import router as jobs_router
from app.api.legacy_routes import sessions_router, shipments_router

# Register new primary routes
app.include_router(jobs_router, prefix="/api/v1", tags=["Clearance Jobs"])

# Register legacy routes for backward compatibility
app.include_router(sessions_router, prefix="/api/v1", tags=["Sessions (Legacy)"])
app.include_router(shipments_router, prefix="/api/v1", tags=["Shipments (Legacy)"])

# Register other routes (emails, vendors, config, categories, etc.)
app.include_router(router, prefix="/api/v1", tags=["Email Agent"])
app.include_router(auth_router, prefix="/api/v1", tags=["Authentication"])

@app.get("/")
async def root():
    """Root endpoint for health checks"""
    return {
        "service": settings.app_name,
        "version": "1.0.0",
        "status": "running",
        "environment": settings.app_env,
        "monitoring": "active" if settings.enable_email_monitoring else "disabled",
        "docs_url": "/docs"
    }

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.debug
    )