from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import uvicorn

from app.config import settings
from app.models.database import init_db, SessionLocal
from app.api.endpoints import router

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
    
    # 2. Start the background email monitor task (if enabled)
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
    lifespan=lifespan  # <--- CRITICAL: Links the background task logic to the app
)

# --- 4. CORS CONFIGURATION (Explicit & Safe) ---
# We explicitly list the allowed origins. This is safer than wildcard (*) 
# and prevents "Access-Control-Allow-Origin" errors with credentials.
origins = [
    "http://localhost:5173",  # Local Vite/Vue
    "http://localhost:3000",  # Local React
    "http://127.0.0.1:5173",  # Localhost IP variant
    "https://mango-plant-010a4750f.3.azurestaticapps.net", # YOUR AZURE FRONTEND
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- 5. REGISTER ROUTES ---
# This pulls in everything from app/api/endpoints.py
app.include_router(router, prefix="/api/v1", tags=["Email Agent"])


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
    # This block is used when running 'python app/main.py' directly locally
    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.debug
    )