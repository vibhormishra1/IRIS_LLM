from __future__ import annotations
import logging
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.analytics.aggregator import get_class_attendance_stats
from app.services.analytics.snapshot_builder import build_weekly_snapshot
from app.services.rag.chroma_manager import store_snapshot
from app.services.llm.ollama_client import get_structured_insight

logger = logging.getLogger(__name__)
DEFAULT_CLASSES = ["CS101", "CS102", "CS103"]
REPORT_SCHEMA = {"report_title": str, "key_findings": list, "recommendations": list}


async def generate_daily_report(db: AsyncSession, class_ids: list[str] = None) -> list[dict]:
    """APScheduler job: runs at 5 PM daily."""
    if class_ids is None:
        class_ids = DEFAULT_CLASSES

    reports = []
    week_number = date.today().isocalendar()[1]

    for class_id in class_ids:
        try:
            snapshot_text = await build_weekly_snapshot(db, class_id, week_number)
            doc_id = f"{class_id}_week{week_number}_{date.today().isoformat()}"
            store_snapshot(
                text=snapshot_text,
                metadata={"class_id": class_id, "week": week_number, "type": "daily"},
                doc_id=doc_id
            )

            stats = await get_class_attendance_stats(db, class_id, days=7)
            prompt = f"""You are IRIS-LLM, an academic attendance reporting engine.
Write a structured daily attendance report. Output ONLY valid JSON. Do NOT invent statistics.

DATA:
- Class: {class_id}
- Date: {date.today().isoformat()}
- Weekly Avg Attendance: {stats['attendance_pct']}%
- Total Records: {stats['total_records']}
- Snapshot: {snapshot_text}

OUTPUT JSON:
{{
    "report_title": "Daily Attendance Report - {class_id} - {date.today().isoformat()}",
    "key_findings": ["finding1", "finding2"],
    "recommendations": ["action1", "action2"]
}}"""

            report_data = await get_structured_insight(prompt, schema=REPORT_SCHEMA)
            report_data["class_id"] = class_id
            report_data["date"] = date.today().isoformat()
            reports.append(report_data)
            logger.info(f"Daily report generated for {class_id}")

        except Exception as e:
            logger.error(f"Report failed for {class_id}: {e}")
            continue

    return reports
