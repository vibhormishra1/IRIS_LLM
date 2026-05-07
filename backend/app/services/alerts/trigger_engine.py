from __future__ import annotations
import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.services.analytics.anomaly_detector import (
    detect_consecutive_absences, detect_at_risk_students, detect_weekly_drop
)
from app.services.alerts.email_service import send_alert_email
from app.core.constants import ATTENDANCE_CRITICAL_THRESHOLD

logger = logging.getLogger(__name__)


async def _get_student_email(db: AsyncSession, student_id: str) -> str | None:
    result = await db.execute(
        text("SELECT email FROM students WHERE student_id = :sid"),
        {"sid": student_id}
    )
    row = result.fetchone()
    return row.email if row and row.email else None


async def _log_alert(db: AsyncSession, student_id: str, alert_type: str, message: str, status: str):
    await db.execute(
        text("""
            INSERT INTO alert_logs (student_id, alert_type, message, sent_via, status)
            VALUES (:sid, :type, :msg, 'EMAIL', :status)
        """),
        {"sid": student_id, "type": alert_type, "msg": message, "status": status}
    )
    await db.commit()


async def run_smart_triggers(db: AsyncSession, class_id: str) -> dict:
    triggered = []

    # Trigger 1: Consecutive absences
    for case in await detect_consecutive_absences(db, class_id):
        sid = case["student_id"]
        msg = (f"IRIS-LLM Alert: {sid} has been absent for {case['consecutive_absences']} "
               f"consecutive classes in {class_id}. Last seen: {case['last_seen']}.")
        email = await _get_student_email(db, sid)
        status = "LOGGED"
        if email:
            ok = await send_alert_email(email, f"Attendance Warning - {class_id}", msg)
            status = "SENT" if ok else "FAILED"
        await _log_alert(db, sid, "CONSECUTIVE_ABSENCE", msg, status)
        triggered.append({"type": "CONSECUTIVE_ABSENCE", "student_id": sid})

    # Trigger 2: At-risk students
    for risk in await detect_at_risk_students(db, class_id, days=30):
        sid = risk["student_id"]
        pct = risk["attendance_pct"]
        severity = "CRITICAL" if pct < ATTENDANCE_CRITICAL_THRESHOLD else "WARNING"
        msg = f"IRIS-LLM {severity}: {sid} attendance in {class_id} is {pct}%, below required threshold."
        email = await _get_student_email(db, sid)
        status = "LOGGED"
        if email:
            ok = await send_alert_email(email, f"Low Attendance {severity} - {class_id}", msg)
            status = "SENT" if ok else "FAILED"
        await _log_alert(db, sid, f"LOW_ATTENDANCE_{severity}", msg, status)
        triggered.append({"type": "LOW_ATTENDANCE", "student_id": sid, "pct": pct})

    # Trigger 3: Weekly class-level drop
    drop = await detect_weekly_drop(db, class_id)
    if drop:
        logger.warning(f"Weekly drop for {class_id}: {drop}")
        triggered.append({"type": "WEEKLY_DROP", "class_id": class_id, **drop})

    logger.info(f"Triggers for {class_id}: {len(triggered)}")
    return {"triggered_count": len(triggered), "triggers": triggered}
