from __future__ import annotations
# FIX Flaw 6: lifespan context manager (not deprecated @on_event).
# FIX Flaw 10: CORS for Vite dev server (localhost:5173).
# FIX: Ollama warmup is AWAITED — not fire-and-forget task.
# FIX: All 4 routers included.

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.core.database import engine, AsyncSessionLocal
from app.core.config import settings
from app.services.vision.enrollment import load_all_embeddings_to_cache
from app.services.llm.ollama_client import warmup_ollama
from app.routes import attendance_routes, analytics_routes, insights_routes, camera_routes

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s"
)
logger = logging.getLogger(__name__)

scheduler = AsyncIOScheduler()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── STARTUP ──
    logger.info("=" * 60)
    logger.info("IRIS-LLM — Starting up")
    logger.info("=" * 60)

    # 1. Load face embeddings into RAM cache
    async with AsyncSessionLocal() as db:
        count = await load_all_embeddings_to_cache(db)
        logger.info(f"Embedding cache ready: {count} embeddings loaded")

    # 2. Prewarm Ollama — await to ensure warmup before first request
    await warmup_ollama()

    # 3. APScheduler — daily report at 5 PM
    from app.services.analytics.report_generator import generate_daily_report

    async def scheduled_daily_report():
        async with AsyncSessionLocal() as db:
            reports = await generate_daily_report(db)
            logger.info(f"Scheduled report generated: {len(reports)} classes")

    scheduler.add_job(
        scheduled_daily_report,
        "cron",
        hour=settings.DAILY_REPORT_HOUR,
        minute=settings.DAILY_REPORT_MINUTE,
        id="daily_report",
        replace_existing=True
    )
    scheduler.start()
    logger.info("Scheduler started — daily reports at "
                f"{settings.DAILY_REPORT_HOUR}:{settings.DAILY_REPORT_MINUTE:02d}")
    logger.info("IRIS-LLM is ready")

    yield  # ── APP RUNNING ──

    # ── SHUTDOWN ──
    scheduler.shutdown(wait=False)
    await engine.dispose()
    logger.info("IRIS-LLM shut down cleanly")


app = FastAPI(
    title="IRIS-LLM — AI Attendance Intelligence",
    version="1.0.0",
    description="Deterministic attendance platform with constrained AI narration",
    lifespan=lifespan
)

# FIX Flaw 10: CORS — React on CRA (3000) or Vite (5173) hitting FastAPI (8000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# All 4 routers
app.include_router(attendance_routes.router, prefix="/api/v1/attendance", tags=["Attendance"])
app.include_router(camera_routes.router,     prefix="/api/v1/camera",     tags=["Camera"])
app.include_router(analytics_routes.router,  prefix="/api/v1/analytics",  tags=["Analytics"])
app.include_router(insights_routes.router,   prefix="/api/v1/insights",   tags=["Insights"])


@app.get("/health")
async def health_check():
    from app.services.vision.embedding_cache import cache_size
    return {
        "status": "running",
        "embedding_cache_size": cache_size()
    }
