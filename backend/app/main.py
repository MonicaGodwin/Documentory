"""PaySplit API — FastAPI application factory."""

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    auth as auth_routes,
)
from app.api.routes import (
    admin,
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
    await _bootstrap()
    from app.services.scheduler import start_scheduler, stop_scheduler

    start_scheduler()
    yield
    stop_scheduler()
    logger.info("paysplit.stopping")


async def _bootstrap() -> None:
    """Idempotent startup: sync schema, seed admin account if none exists."""
    from sqlalchemy import select

    from app.core.security import hash_password
    from app.db import Base, SessionLocal, engine
    from app.models import User, UserRole

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as db:
        admin_exists = (
            await db.execute(select(User).where(User.role == UserRole.admin))
        ).first()
        if not admin_exists:
            admin_email = "admin@paysplit.dev"
            admin_password = "Admin123!"  # change after first login in production
            db.add(
                User(
                    first_name="Admin",
                    last_name="PaySplit",
                    email=admin_email,
                    password_hash=hash_password(admin_password),
                    email_verified=True,
                    role=UserRole.admin,
                )
            )
            await db.commit()
            logger.warning(
                "admin.seeded",
                email=admin_email,
                note="default password — change it after first login",
            )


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
app.include_router(admin.router)


@app.get("/health")
async def health() -> dict:
    """Liveness/readiness probe (Render)."""
    return {"status": "ok", "service": "paysplit-api"}
