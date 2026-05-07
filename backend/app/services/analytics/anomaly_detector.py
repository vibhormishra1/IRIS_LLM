from __future__ import annotations
import logging
from datetime import date, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.constants import (
    CONSECUTIVE_ABSENCE_TRIGGER, WEEKLY_DROP_TRIGGER_PERCENT, ATTENDANCE_RISK_THRESHOLD
)

logger = logging.getLogger(__name__)


async def detect_consecutive_absences(db: AsyncSession, class_id: str) -> list[dict]:
    """Finds students with N+ consecutive recent absences."""
    result = await db.execute(
        text("""
            WITH ranked AS (
                SELECT student_id, date, status,
                       ROW_NUMBER() OVER (PARTITION BY student_id ORDER BY date DESC) AS rn
                FROM daily_attendance WHERE class_id = :class_id
            ),
            streaks AS (
                SELECT student_id,
                       COUNT(*) AS consecutive_absences,
                       MAX(date) AS last_seen
                FROM ranked
                WHERE status = 'ABSENT' AND rn <= :threshold
                GROUP BY student_id
                HAVING COUNT(*) >= :threshold
            )
            SELECT student_id, consecutive_absences, last_seen FROM streaks
        """),
        {"class_id": class_id, "threshold": CONSECUTIVE_ABSENCE_TRIGGER}
    )
    return [
        {"student_id": r.student_id,
         "consecutive_absences": r.consecutive_absences,
         "last_seen": str(r.last_seen)}
        for r in result.fetchall()
    ]


async def detect_at_risk_students(
    db: AsyncSession, class_id: str, days: int = 30
) -> list[dict]:
    since = date.today() - timedelta(days=days)
    result = await db.execute(
        text("""
            SELECT student_id,
                   ROUND(
                       100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
                   ) AS attendance_pct
            FROM daily_attendance
            WHERE class_id = :class_id AND date >= :since
            GROUP BY student_id
            HAVING ROUND(
                100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
            ) < :threshold
        """),
        {"class_id": class_id, "since": since, "threshold": ATTENDANCE_RISK_THRESHOLD}
    )
    return [
        {"student_id": r.student_id, "attendance_pct": float(r.attendance_pct)}
        for r in result.fetchall()
    ]


async def detect_weekly_drop(db: AsyncSession, class_id: str) -> dict | None:
    today = date.today()
    this_week_start = today - timedelta(days=today.weekday())
    last_week_start = this_week_start - timedelta(weeks=1)
    last_week_end = this_week_start - timedelta(days=1)

    async def get_avg(from_d, to_d):
        r = await db.execute(
            text("""
                SELECT ROUND(
                    100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
                ) AS avg_pct
                FROM daily_attendance
                WHERE class_id = :cid AND date BETWEEN :from_d AND :to_d
            """),
            {"cid": class_id, "from_d": from_d, "to_d": to_d}
        )
        row = r.fetchone()
        return float(row.avg_pct or 0)

    this_week_avg = await get_avg(this_week_start, today)
    last_week_avg = await get_avg(last_week_start, last_week_end)

    if last_week_avg == 0:
        return None

    drop = last_week_avg - this_week_avg
    if drop >= WEEKLY_DROP_TRIGGER_PERCENT:
        return {
            "anomaly_type": "WEEKLY_DROP",
            "last_week_avg": last_week_avg,
            "this_week_avg": this_week_avg,
            "drop_percent": round(drop, 2)
        }
    return None
