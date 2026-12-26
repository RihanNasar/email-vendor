import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import (
    account,
    agents,
    billing,
    connections,
    customers,
    inbox,
    insights,
    invoices,
    outbox,
    partners,
    platform,
    public,
    quotes,
    rates,
    receivables,
    shipments,
    system,
    whatsapp,
)
from app.api import settings as settings_api
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import changes_need, public_access

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# It writes down whole addresses, and some of those are a key in themselves.
logging.getLogger("httpx").setLevel(logging.WARNING)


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

# What a role needs to change something in each area. None: the routes decide for themselves.
for module, permission in (
    (account, None),
    (platform, None),
    (billing, None),
    (settings_api, None),
    (connections, None),
    (inbox, "mail"),
    (outbox, "mail"),
    (agents, "manage"),
    (quotes, "quotes"),
    (partners, "contacts"),
    (rates, "contacts"),
    (customers, "contacts"),
    (shipments, "shipments"),
    (invoices, "invoices"),
    (receivables, "invoices"),
    (insights, None),
):
    app.include_router(
        module.router,
        prefix="/api/v1",
        tags=[module.__name__.rsplit(".", 1)[-1]],
        dependencies=[Depends(changes_need(permission))] if permission else [],
    )
app.include_router(billing.hook, prefix="/api/v1", tags=["billing"])
app.include_router(billing.website, prefix="/api/v1", tags=["website"])
app.include_router(whatsapp.hook, prefix="/api/v1", tags=["whatsapp"])
app.include_router(system.router, prefix="/api/v1", tags=["system"])
app.include_router(public.router, prefix="/api/v1", tags=["public"], dependencies=[Depends(public_access)])


@app.get("/api/v1/health")
def health():
    """Fails when the database is unreachable, so the platform can restart us."""
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok"}
