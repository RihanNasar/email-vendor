import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import account, agents, customers, inbox, insights, invoices, outbox, partners, public, quotes, shipments
from app.api import settings as settings_api
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import public_access

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    from app.core.migrate import upgrade

    if settings.app_env == "production" and settings.sqlalchemy_url.startswith("sqlite"):
        log.warning("No database configured: using a SQLite file inside the container, which is lost on redeploy")
    upgrade()
    worker = None
    if settings.enable_worker:
        from app.worker import Worker

        worker = Worker()
        worker.start()
    yield
    if worker:
        worker.stop()


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)

for module in (
    account,
    settings_api,
    inbox,
    outbox,
    agents,
    quotes,
    partners,
    customers,
    shipments,
    invoices,
    insights,
):
    app.include_router(module.router, prefix="/api/v1", tags=[module.__name__.rsplit(".", 1)[-1]])
app.include_router(public.router, prefix="/api/v1", tags=["public"], dependencies=[Depends(public_access)])


@app.get("/api/v1/health")
def health():
    """Fails when the database is unreachable, so the platform can restart us."""
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}
