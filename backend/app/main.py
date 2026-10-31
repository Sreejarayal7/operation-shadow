import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security_headers import SecurityHeadersMiddleware
from app.db.session import get_db
from app.routers import (
    account,
    audit,
    auth,
    candidates,
    cases,
    dashboard,
    datasets,
    decisions,
    entities,
    evidence,
    graph,
    members,
    mentions,
    timeline,
)
from app.services.job_runner import process_all_queued

logger = logging.getLogger("operation_shadow")

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup_task = None
    if settings.auto_process:
        # Recover and process queued evidence without delaying startup.
        startup_task = asyncio.create_task(asyncio.to_thread(process_all_queued))
    yield
    del startup_task


app = FastAPI(
    title="Operation Shadow API",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

# Only the origins listed in CORS_ORIGINS (.env) may call this API from a browser.
app.add_middleware(SecurityHeadersMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth.router)
app.include_router(cases.router)
app.include_router(members.router)
app.include_router(evidence.router)
app.include_router(mentions.router)
app.include_router(candidates.router)
app.include_router(decisions.router)
app.include_router(graph.router)
app.include_router(entities.router)
app.include_router(timeline.router)
app.include_router(datasets.router)
app.include_router(dashboard.router)
app.include_router(audit.router)
app.include_router(account.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/health/db")
def health_db(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        # Log the real error on the server; never send database details to the client.
        logger.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {"status": "ok", "database": "connected"}