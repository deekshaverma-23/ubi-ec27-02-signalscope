"""
FastAPI Application Entrypoint for SignalScope (UBI-EC27-02).
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.api import assessments, auth, chat, governance, signals, stats
from backend.app.core.config import settings
from backend.app.core.exceptions import register_exception_handlers
from backend.app.core.logging import RequestContextMiddleware, configure_logging
from backend.app.db.init_db import init_database
from backend.app.db.seed import seed_demo_users

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_database()
    seed_demo_users()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Pharmacovigilance Adverse Event Triage platform combining deterministic "
        "FAERS disproportionality statistics (PRR, ROR, 95% CI), FDA SPL label RAG, "
        "and a bounded LangGraph Signal Assessment Agent with mandatory physician approval."
    ),
    lifespan=lifespan,
)

origins = [o.strip() for o in settings.CORS_ORIGINS.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)


@app.get("/health", tags=["Health"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "signalscope-backend", "version": settings.APP_VERSION}


app.include_router(auth.router)
app.include_router(signals.router)
app.include_router(stats.router)
app.include_router(chat.router)
app.include_router(assessments.router)
app.include_router(governance.router)
