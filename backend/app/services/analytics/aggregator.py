from __future__ import annotations
import logging
from datetime import date, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

logger = logging.getLogger(__name__)


async def get_class_attendance_stats(db: AsyncSession, class_id: str, days: int = 30) -> dict:
    since = date.today() - timedelta(days=days)
    result = await db.execute(
        text("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'PRESENT') AS total_present,
                COUNT(*) AS total_records,
                ROUND(
                    100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
                ) AS attendance_pct
            FROM daily_attendance
            WHERE class_id = :class_id AND date >= :since
        """),
        {"class_id": class_id, "since": since}
    )
    row = result.fetchone()
    return {
        "class_id": class_id,
        "period_days": days,
        "total_present": row.total_present or 0,
        "total_records": row.total_records or 0,
        "attendance_pct": float(row.attendance_pct or 0)
    }


async def get_student_attendance_stats(
    db: AsyncSession, student_id: str, class_id: str, days: int = 30
) -> dict:
    since = date.today() - timedelta(days=days)
    result = await db.execute(
        text("""
            SELECT
                COUNT(*) FILTER (WHERE status = 'PRESENT') AS present_count,
                COUNT(*) AS total_days,
                ROUND(
                    100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
                ) AS attendance_pct
            FROM daily_attendance
            WHERE student_id = :student_id AND class_id = :class_id AND date >= :since
        """),
        {"student_id": student_id, "class_id": class_id, "since": since}
    )
    row = result.fetchone()
    return {
        "student_id": student_id,
        "class_id": class_id,
        "present_count": row.present_count or 0,
        "total_days": row.total_days or 0,
        "attendance_pct": float(row.attendance_pct or 0)
    }


async def get_weekly_breakdown(db: AsyncSession, class_id: str, weeks: int = 4) -> list[dict]:
    since = date.today() - timedelta(weeks=weeks)
    result = await db.execute(
        text("""
            SELECT
                DATE_TRUNC('week', date)::date AS week_start,
                ROUND(
                    100.0 * COUNT(*) FILTER (WHERE status = 'PRESENT') / NULLIF(COUNT(*), 0), 2
                ) AS avg_pct
            FROM daily_attendance
            WHERE class_id = :class_id AND date >= :since
            GROUP BY week_start
            ORDER BY week_start ASC
        """),
        {"class_id": class_id, "since": since}
    )
    return [
        {"week_start": str(r.week_start), "avg_attendance_pct": float(r.avg_pct or 0)}
        for r in result.fetchall()
    ]


async def get_daily_attendance_for_chart(
    db: AsyncSession, class_id: str, days: int = 14
) -> list[dict]:
    since = date.today() - timedelta(days=days)
    result = await db.execute(
        text("""
            SELECT
                date,
                COUNT(*) FILTER (WHERE status = 'PRESENT') AS present_count,
                COUNT(*) AS total_students
            FROM daily_attendance
            WHERE class_id = :class_id AND date >= :since
            GROUP BY date
            ORDER BY date ASC
        """),
        {"class_id": class_id, "since": since}
    )
    return [
        {
            "date": str(r.date),
            "present": r.present_count,
            "total": r.total_students,
            "pct": round(100.0 * r.present_count / max(r.total_students, 1), 1)
        }
        for r in result.fetchall()
    ]
