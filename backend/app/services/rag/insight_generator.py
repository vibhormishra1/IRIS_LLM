from __future__ import annotations
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.rag.chroma_manager import retrieve_context
from app.services.rag.prompt_builder import build_insights_prompt, build_student_prompt
from app.services.llm.ollama_client import get_structured_insight
from app.services.analytics.aggregator import get_class_attendance_stats, get_student_attendance_stats
from app.services.analytics.anomaly_detector import detect_at_risk_students

logger = logging.getLogger(__name__)

INSIGHT_SCHEMA = {"summary": str, "detected_anomaly": str, "recommendation": str, "confidence": str}


async def generate_class_insight(db: AsyncSession, class_id: str) -> dict:
    stats = await get_class_attendance_stats(db, class_id, days=30)
    at_risk = await detect_at_risk_students(db, class_id, days=30)

    sql_data = {
        "class_id": class_id,
        "attendance_pct": stats["attendance_pct"],
        "at_risk_count": len(at_risk),
        "total_records": stats["total_records"],
        "period_days": 30
    }

    context = retrieve_context(
        f"attendance anomaly trend patterns {class_id}",
        n_results=2,
        class_id=class_id
    )

    prompt = build_insights_prompt(
        query="What is the overall attendance status and are there concerns?",
        intent="CLASS_SUMMARY",
        sql_data=sql_data,
        chroma_context=context
    )

    return await get_structured_insight(prompt, schema=INSIGHT_SCHEMA)


async def generate_student_insight(db: AsyncSession, student_id: str, class_id: str) -> dict:
    stats = await get_student_attendance_stats(db, student_id, class_id, days=30)
    context = retrieve_context(
        f"student attendance risk {class_id}",
        n_results=2,
        class_id=class_id
    )
    prompt = build_student_prompt(stats, context)
    return await get_structured_insight(prompt, schema=INSIGHT_SCHEMA)
