"""PaySplit API — FastAPI application factory."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    auth as auth_routes,
)
from app.api.routes import (
    beneficiaries,
    dashboard,
    kyc,
    rules,
    splits,
    transactions,
    wallets,
    webhooks,
)
from app.config import settings

structlog.configure(
    processors=[
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(20),
)
logger = structlog.get_logger("paysplit")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("paysplit.starting", env=settings.app_env)
    yield
    logger.info("paysplit.stopping")


app = FastAPI(
    title="PaySplit API",
    version="0.1.0",
    description="Salary-splitting API: wallets, beneficiaries, split rules, double-entry ledger.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(auth_routes.router)
app.include_router(kyc.router)
app.include_router(wallets.router)
app.include_router(beneficiaries.router)
app.include_router(rules.router)
app.include_router(splits.router)
app.include_router(transactions.router)
app.include_router(dashboard.router)
app.include_router(webhooks.router)


@app.get("/health")
async def health() -> dict:
    """Liveness/readiness probe (Render)."""
    return {"status": "ok", "service": "paysplit-api"}
