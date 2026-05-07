from __future__ import annotations
from datetime import date

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import (
    ATTENDANCE_STATUS_ABSENT,
    ATTENDANCE_STATUS_PRESENT,
    RESOLUTION_AI_ONLY,
    RESOLUTION_HYBRID_RECONCILED,
    RESOLUTION_UNRESOLVED_ABSENT,
)
from app.services.vision.attendance_engine import AttendanceEngine


async def finalize_reconciliation(
    db: AsyncSession,
    class_id: str,
    engine: AttendanceEngine,
    all_student_ids: list[str],
    attendance_date: date | None = None,
) -> dict:
    if attendance_date is None:
        attendance_date = date.today()

    present = []
    absent = []
    verification_rows = []

    for student_id in all_student_ids:
        ai_eval = engine.evaluate_student(student_id)
        qr_result = await db.execute(
            text("""
                SELECT COUNT(*) AS total
                FROM qr_scans qs
                JOIN qr_sessions s ON s.session_id = qs.session_id
                WHERE s.class_id = :class_id
                  AND qs.student_id = :student_id
                  AND qs.verified = TRUE
                  AND qs.consumed = TRUE
            """),
            {"class_id": class_id, "student_id": student_id},
        )
        qr_verified = (qr_result.fetchone().total or 0) > 0

        if ai_eval["ai_confidence"] == "HIGH":
            final_status = ATTENDANCE_STATUS_PRESENT
            resolution_source = RESOLUTION_AI_ONLY
        elif qr_verified:
            final_status = ATTENDANCE_STATUS_PRESENT
            resolution_source = RESOLUTION_HYBRID_RECONCILED
        else:
            final_status = ATTENDANCE_STATUS_ABSENT
            resolution_source = RESOLUTION_UNRESOLVED_ABSENT

        await db.execute(
            text("""
                INSERT INTO daily_attendance
                    (date, student_id, class_id, status, resolution_source, ai_confidence, qr_verified, anomaly_flag)
                VALUES
                    (:date, :student_id, :class_id, :status, :resolution_source, :ai_confidence, :qr_verified, FALSE)
                ON CONFLICT (date, student_id, class_id)
                DO UPDATE SET
                    status = EXCLUDED.status,
                    resolution_source = EXCLUDED.resolution_source,
                    ai_confidence = EXCLUDED.ai_confidence,
                    qr_verified = EXCLUDED.qr_verified,
                    anomaly_flag = EXCLUDED.anomaly_flag,
                    marked_at = NOW()
            """),
            {
                "date": attendance_date,
                "student_id": student_id,
                "class_id": class_id,
                "status": final_status,
                "resolution_source": resolution_source,
                "ai_confidence": ai_eval["ai_confidence"],
                "qr_verified": qr_verified,
            },
        )
        await db.execute(
            text("""
                INSERT INTO attendance_verification_log
                    (student_id, class_id, ai_detected, ai_confidence, qr_verified, final_status, resolution_source)
                VALUES
                    (:student_id, :class_id, :ai_detected, :ai_confidence, :qr_verified, :final_status, :resolution_source)
            """),
            {
                "student_id": student_id,
                "class_id": class_id,
                "ai_detected": ai_eval["ai_detected"],
                "ai_confidence": ai_eval["ai_confidence"],
                "qr_verified": qr_verified,
                "final_status": final_status,
                "resolution_source": resolution_source,
            },
        )

        bucket = present if final_status == ATTENDANCE_STATUS_PRESENT else absent
        bucket.append(student_id)
        verification_rows.append({
            "student_id": student_id,
            "ai_confidence": ai_eval["ai_confidence"],
            "qr_verified": qr_verified,
            "final_status": final_status,
            "resolution_source": resolution_source,
        })

    await db.commit()
    engine._scan_windows.clear()
    return {
        "class_id": class_id,
        "present": present,
        "absent": absent,
        "verification": verification_rows,
    }
