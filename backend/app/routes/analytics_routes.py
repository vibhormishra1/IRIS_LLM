from __future__ import annotations
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.database import get_db
from app.services.analytics.aggregator import (
    get_class_attendance_stats, get_student_attendance_stats,
    get_daily_attendance_for_chart, get_weekly_breakdown
)
from app.services.analytics.anomaly_detector import (
    detect_at_risk_students, detect_consecutive_absences
)

router = APIRouter()


@router.get("/class/{class_id}/stats")
async def class_stats(class_id: str, days: int = 30, db: AsyncSession = Depends(get_db)):
    return await get_class_attendance_stats(db, class_id, days)


@router.get("/class/{class_id}/chart")
async def class_chart(class_id: str, days: int = 14, db: AsyncSession = Depends(get_db)):
    return await get_daily_attendance_for_chart(db, class_id, days)


@router.get("/class/{class_id}/weekly")
async def weekly_trend(class_id: str, weeks: int = 4, db: AsyncSession = Depends(get_db)):
    return await get_weekly_breakdown(db, class_id, weeks)


@router.get("/class/{class_id}/at-risk")
async def at_risk(class_id: str, db: AsyncSession = Depends(get_db)):
    return await detect_at_risk_students(db, class_id)


@router.get("/class/{class_id}/anomalies")
async def anomalies(class_id: str, db: AsyncSession = Depends(get_db)):
    return {
        "consecutive_absences": await detect_consecutive_absences(db, class_id),
        "at_risk_students": await detect_at_risk_students(db, class_id)
    }


@router.get("/student/{student_id}/{class_id}")
async def student_stats(
    student_id: str, class_id: str, days: int = 30,
    db: AsyncSession = Depends(get_db)
):
    return await get_student_attendance_stats(db, student_id, class_id, days)
