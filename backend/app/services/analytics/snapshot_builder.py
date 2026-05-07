from __future__ import annotations
import logging
from datetime import date
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.services.analytics.aggregator import get_class_attendance_stats
from app.services.analytics.anomaly_detector import detect_at_risk_students, detect_consecutive_absences

logger = logging.getLogger(__name__)


async def build_weekly_snapshot(db: AsyncSession, class_id: str, week_number: int) -> str:
    """Generates human-readable snapshot string from pure SQL data for ChromaDB storage."""
    stats = await get_class_attendance_stats(db, class_id, days=7)
    at_risk = await detect_at_risk_students(db, class_id, days=7)
    consecutive = await detect_consecutive_absences(db, class_id)

    snapshot = (
        f"{class_id} | Week {week_number} | "
        f"Avg Attendance: {stats['attendance_pct']}% | "
        f"At-Risk Students: {len(at_risk)} | "
        f"Consecutive Absences Alert: {len(consecutive)} students | "
        f"Recorded: {date.today().isoformat()}"
    )

    await db.execute(
        text("""
            INSERT INTO attendance_snapshots
                (class_id, week_number, snapshot_date, summary_text, avg_attendance, anomaly_flag)
            VALUES (:class_id, :week, :snap_date, :text, :avg, :flag)
        """),
        {
            "class_id": class_id,
            "week": week_number,
            "snap_date": date.today(),
            "text": snapshot,
            "avg": stats['attendance_pct'],
            "flag": len(at_risk) > 0 or len(consecutive) > 0
        }
    )
    await db.commit()
    logger.info(f"Snapshot built: {snapshot}")
    return snapshot
