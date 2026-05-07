from __future__ import annotations
# FIX: Per-class engine dict — no global singleton that corrupts state across classes.
# FIX: Engine destroyed on finalize to prevent memory leaks.

import cv2
import uuid
import logging
import asyncio
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.core.database import get_db
from app.core.config import settings
from app.services.vision.detector import detect_and_crop_faces
from app.services.vision.matcher import match_faces_in_frame
from app.services.vision.attendance_engine import (
    AttendanceEngine, create_scan_record, log_scan_detections
)
from app.services.alerts.websocket_manager import websocket_manager
from app.services.qr.qr_manager import create_rotating_qr, verify_qr_for_student
from app.services.qr.reconciliation import finalize_reconciliation

router = APIRouter()
logger = logging.getLogger(__name__)

# Dict of engines per class_id — multiple classes can run simultaneously
_engines: dict[str, AttendanceEngine] = {}
_fallback_tasks_started: set[str] = set()


def _get_engine(class_id: str) -> AttendanceEngine:
    if class_id not in _engines:
        _engines[class_id] = AttendanceEngine(class_id)
        logger.info(f"AttendanceEngine created for class: {class_id}")
    return _engines[class_id]


async def _get_class_student_ids(db: AsyncSession, class_id: str) -> list[str]:
    result = await db.execute(
        text("SELECT student_id FROM students WHERE class_id = :cid"),
        {"cid": class_id}
    )
    return [row.student_id for row in result.fetchall()]


async def _send_fallback_alerts(db: AsyncSession, class_id: str) -> dict:
    engine = _get_engine(class_id)
    all_students = await _get_class_student_ids(db, class_id)
    low_confidence = engine.get_low_confidence_students(all_students)
    delivered = 0
    for item in low_confidence:
        ok = await websocket_manager.send_student(item["student_id"], {
            "type": "FALLBACK_REQUIRED",
            "class_id": class_id,
            "message": "AI verification incomplete. Please scan backup QR.",
            "ai_confidence": item["ai_confidence"],
            "detections": item["detections"],
        })
        delivered += 1 if ok else 0
    await websocket_manager.broadcast_class(class_id, {
        "type": "FALLBACK_TRIGGERED",
        "class_id": class_id,
        "students": low_confidence,
        "delivered_count": delivered,
    })
    return {"students": low_confidence, "delivered_count": delivered}


async def _delayed_fallback_job(class_id: str):
    await asyncio.sleep(settings.FALLBACK_TRIGGER_SECONDS)
    from app.core.database import AsyncSessionLocal
    async with AsyncSessionLocal() as db:
        await _send_fallback_alerts(db, class_id)


def _ensure_fallback_task(background_tasks: BackgroundTasks, class_id: str) -> None:
    if class_id in _fallback_tasks_started:
        return
    _fallback_tasks_started.add(class_id)
    background_tasks.add_task(_delayed_fallback_job, class_id)


@router.websocket("/ws/student/{student_id}")
async def student_socket(websocket: WebSocket, student_id: str):
    await websocket_manager.connect_student(student_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_manager.disconnect_student(student_id, websocket)


@router.websocket("/ws/class/{class_id}")
async def class_socket(websocket: WebSocket, class_id: str):
    await websocket_manager.connect_class(class_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        websocket_manager.disconnect_class(class_id, websocket)


@router.post("/scan")
async def process_frame(
    class_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db)
):
    """
    Called every 30s. Captures from webcam, detects, matches, records.
    Pipeline:
    1. Capture frame
    2. Detect + crop faces
    3. Match faces
    4. Create scan record (FK-safe)
    5. Log detections
    6. Update 2-of-3 confidence window
    """
    session_id = str(uuid.uuid4())[:8]
    engine = _get_engine(class_id)
    _ensure_fallback_task(background_tasks, class_id)

    cap = cv2.VideoCapture(0)
    ret, frame = cap.read()
    cap.release()

    if not ret or frame is None:
        raise HTTPException(status_code=500, detail="Failed to capture frame from camera")

    crops = detect_and_crop_faces(frame, session_id)
    detections = match_faces_in_frame(crops)

    # Create scan record FIRST — foreign key requires this before attendance_logs
    scan_id = await create_scan_record(db, class_id, len(crops))
    if detections:
        await log_scan_detections(db, scan_id, detections)

    detected_ids = [d["student_id"] for d in detections]
    engine.record_scan(detected_ids)
    state = engine.get_state(await _get_class_student_ids(db, class_id))
    await websocket_manager.broadcast_class(class_id, {"type": "AI_SCAN_UPDATE", "state": state})

    return {
        "scan_id": scan_id,
        "session_id": session_id,
        "faces_detected": len(crops),
        "students_identified": len(detections),
        "detections": detections,
        "window_state": engine.get_window_state(),
        "confidence_state": state,
    }


@router.post("/finalize/{class_id}")
async def finalize_session(class_id: str, db: AsyncSession = Depends(get_db)):
    """
    Called at end of class. Applies deterministic 2-of-3 + QR reconciliation.
    """
    from app.services.alerts.trigger_engine import run_smart_triggers

    engine = _get_engine(class_id)

    result = await db.execute(
        text("SELECT student_id FROM students WHERE class_id = :cid"),
        {"cid": class_id}
    )
    all_students = [row.student_id for row in result.fetchall()]

    attendance_result = await finalize_reconciliation(db, class_id, engine, all_students)
    triggers = await run_smart_triggers(db, class_id)

    # Remove engine after finalize to free memory
    if class_id in _engines:
        del _engines[class_id]
    _fallback_tasks_started.discard(class_id)

    return {
        "status": "finalized",
        "class_id": class_id,
        "attendance": attendance_result,
        "alerts_triggered": triggers["triggered_count"]
    }


@router.post("/qr/{class_id}")
async def generate_qr(class_id: str, background_tasks: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    _get_engine(class_id)
    _ensure_fallback_task(background_tasks, class_id)
    qr = await create_rotating_qr(db, class_id)
    return {"status": "success", **qr}


@router.post("/qr/verify")
async def verify_qr(student_id: str, token: str, db: AsyncSession = Depends(get_db)):
    try:
        result = await verify_qr_for_student(db, token, student_id)
        await websocket_manager.broadcast_class(result["class_id"], {
            "type": "QR_VERIFIED",
            "student_id": student_id,
            "class_id": result["class_id"],
        })
        return {"status": "success", **result}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/fallback/{class_id}")
async def trigger_fallback_now(class_id: str, db: AsyncSession = Depends(get_db)):
    result = await _send_fallback_alerts(db, class_id)
    return {"status": "success", **result}


@router.get("/status/{class_id}")
async def engine_status(class_id: str):
    """Returns current scan window state without triggering a scan."""
    if class_id not in _engines:
        return {"class_id": class_id, "status": "no active session", "window_state": {}}
    return {
        "class_id": class_id,
        "status": "active",
        "window_state": _engines[class_id].get_window_state()
    }
