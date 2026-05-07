from __future__ import annotations
# FIX Flaw 4: Uses deque(maxlen=settings.SCANS_WINDOW) — no broken circular index arithmetic.
# FIX: New students entering mid-session start with empty window, not prefilled False.
# FIX Flaw 13: Creates scan record BEFORE attendance_logs INSERT.

import logging
from datetime import date
from collections import defaultdict, deque
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.config import settings
from app.core.constants import ATTENDANCE_STATUS_PRESENT, ATTENDANCE_STATUS_ABSENT

logger = logging.getLogger(__name__)


class AttendanceEngine:
    def __init__(self, class_id: str):
        self.class_id = class_id
        self._scan_windows: dict[str, deque] = defaultdict(
            lambda: deque(maxlen=settings.SCANS_WINDOW)
        )

    def record_scan(self, detected_student_ids: list[str]) -> None:
        """
        Record one scan event.
        Detected students get True appended.
        Previously-seen-but-absent students get False.
        New students entering for the first time start their window here.
        """
        detected_set = set(detected_student_ids)
        all_known = set(self._scan_windows.keys()) | detected_set

        for sid in all_known:
            self._scan_windows[sid].append(sid in detected_set)

        logger.debug(f"[{self.class_id}] Scan: detected={detected_set}")

    def evaluate_student(self, student_id: str) -> dict:
        window = list(self._scan_windows.get(student_id, []))
        detections = sum(window)
        confidence = "HIGH" if detections >= settings.SCANS_REQUIRED else "LOW"
        return {
            "student_id": student_id,
            "scan_window": window,
            "detections": detections,
            "ai_detected": detections > 0,
            "ai_confidence": confidence,
        }

    def get_present_students(self) -> list[str]:
        """
        2-of-3 rule by default: PRESENT if detected in settings.SCANS_REQUIRED scans
        inside settings.SCANS_WINDOW scans.
        Only evaluates students with a full window.
        """
        return [
            sid for sid, window in self._scan_windows.items()
            if len(window) >= settings.SCANS_WINDOW
            and sum(window) >= settings.SCANS_REQUIRED
        ]

    def get_low_confidence_students(self, all_student_ids: list[str]) -> list[dict]:
        return [
            self.evaluate_student(student_id)
            for student_id in all_student_ids
            if self.evaluate_student(student_id)["ai_confidence"] == "LOW"
        ]

    def get_state(self, all_student_ids: list[str] | None = None) -> dict:
        student_ids = all_student_ids or list(self._scan_windows.keys())
        evaluations = [self.evaluate_student(student_id) for student_id in student_ids]
        return {
            "class_id": self.class_id,
            "rule": f"{settings.SCANS_REQUIRED}-of-{settings.SCANS_WINDOW}",
            "students": evaluations,
            "high_confidence_count": sum(1 for item in evaluations if item["ai_confidence"] == "HIGH"),
            "low_confidence_count": sum(1 for item in evaluations if item["ai_confidence"] == "LOW"),
        }

    async def finalize_attendance(
        self,
        db: AsyncSession,
        all_student_ids: list[str],
        attendance_date: date | None = None
    ) -> dict:
        """Write final PRESENT/ABSENT to daily_attendance for all enrolled students."""
        if attendance_date is None:
            attendance_date = date.today()

        present_ids = set(self.get_present_students())
        results = {"present": [], "absent": []}

        for student_id in all_student_ids:
            status = ATTENDANCE_STATUS_PRESENT if student_id in present_ids else ATTENDANCE_STATUS_ABSENT
            await db.execute(
                text("""
                    INSERT INTO daily_attendance (date, student_id, class_id, status)
                    VALUES (:date, :student_id, :class_id, :status)
                    ON CONFLICT (date, student_id, class_id)
                    DO UPDATE SET status = EXCLUDED.status, marked_at = NOW()
                """),
                {"date": attendance_date, "student_id": student_id,
                 "class_id": self.class_id, "status": status}
            )
            results["present" if status == ATTENDANCE_STATUS_PRESENT else "absent"].append(student_id)

        await db.commit()
        self._scan_windows.clear()  # Reset for next session
        logger.info(f"[{self.class_id}] Finalized: {len(results['present'])} present, "
                    f"{len(results['absent'])} absent")
        return results

    def get_window_state(self) -> dict:
        return {sid: list(w) for sid, w in self._scan_windows.items()}


async def create_scan_record(db: AsyncSession, class_id: str, face_count: int) -> int:
    """Creates classroom_scan record. MUST be called before attendance_logs INSERT."""
    result = await db.execute(
        text("""
            INSERT INTO classroom_scans (class_id, total_faces_detected)
            VALUES (:class_id, :face_count)
            RETURNING scan_id
        """),
        {"class_id": class_id, "face_count": face_count}
    )
    await db.commit()
    return result.scalar_one()


async def log_scan_detections(db: AsyncSession, scan_id: int, detections: list[dict]) -> None:
    """Audit trail: logs each face match to attendance_logs."""
    for d in detections:
        await db.execute(
            text("""
                INSERT INTO attendance_logs (student_id, scan_id, similarity_score)
                VALUES (:student_id, :scan_id, :score)
            """),
            {"student_id": d["student_id"], "scan_id": scan_id, "score": d["confidence"]}
        )
    await db.commit()
