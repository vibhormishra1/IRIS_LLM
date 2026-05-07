from __future__ import annotations
# Student CRUD + Enrollment pipeline + Daily attendance lookup
# THIS FILE WAS MISSING FROM ALL PREVIOUS AI OUTPUTS — server threw ImportError without it.

import cv2
import numpy as np
import logging
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.core.database import get_db
from app.services.vision.enrollment import enroll_student_images

router = APIRouter()
logger = logging.getLogger(__name__)


class StudentCreate(BaseModel):
    student_id: str
    name: str
    email: str | None = None
    class_id: str


@router.post("/students")
async def create_student(payload: StudentCreate, db: AsyncSession = Depends(get_db)):
    """Register a new student in the students table."""
    await db.execute(
        text("""
            INSERT INTO students (student_id, name, email, class_id)
            VALUES (:student_id, :name, :email, :class_id)
            ON CONFLICT (student_id) DO UPDATE SET name = EXCLUDED.name,
                email = EXCLUDED.email, class_id = EXCLUDED.class_id
        """),
        {
            "student_id": payload.student_id,
            "name": payload.name,
            "email": payload.email,
            "class_id": payload.class_id
        }
    )
    await db.commit()
    return {"status": "created", "student_id": payload.student_id}


@router.post("/students/{student_id}/enroll")
async def enroll_student(
    student_id: str,
    front: UploadFile = File(...),
    left: UploadFile = File(None),
    right: UploadFile = File(None),
    natural: UploadFile = File(None),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload face images for enrollment.
    Minimum: front image required.
    Accepts up to 4 angles for better matching accuracy.
    """
    # Verify student exists
    result = await db.execute(
        text("SELECT student_id FROM students WHERE student_id = :sid"),
        {"sid": student_id}
    )
    if not result.fetchone():
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found. Create student first.")

    async def read_image(upload: UploadFile | None) -> np.ndarray | None:
        if upload is None:
            return None
        data = await upload.read()
        arr = np.frombuffer(data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        return img

    images = {}
    front_img = await read_image(front)
    if front_img is None:
        raise HTTPException(status_code=400, detail="Front image is required")
    images["front"] = front_img

    for angle, upload in [("left", left), ("right", right), ("natural", natural)]:
        img = await read_image(upload)
        if img is not None:
            images[angle] = img

    result = await enroll_student_images(db, student_id, images)
    return {"student_id": student_id, **result}


@router.get("/students")
async def list_students(class_id: str | None = None, db: AsyncSession = Depends(get_db)):
    """List all students, optionally filtered by class."""
    if class_id:
        result = await db.execute(
            text("SELECT student_id, name, email, class_id FROM students WHERE class_id = :cid"),
            {"cid": class_id}
        )
    else:
        result = await db.execute(
            text("SELECT student_id, name, email, class_id FROM students")
        )
    rows = result.fetchall()
    return [{"student_id": r.student_id, "name": r.name,
             "email": r.email, "class_id": r.class_id} for r in rows]


@router.get("/daily/{class_id}/{date_str}")
async def get_daily_attendance(
    class_id: str,
    date_str: str,
    db: AsyncSession = Depends(get_db)
):
    """Get attendance for a specific class on a specific date (YYYY-MM-DD)."""
    result = await db.execute(
        text("""
            SELECT da.student_id, s.name, da.status, da.marked_at
            FROM daily_attendance da
            JOIN students s ON da.student_id = s.student_id
            WHERE da.class_id = :class_id AND da.date = :date
            ORDER BY s.name
        """),
        {"class_id": class_id, "date": date_str}
    )
    rows = result.fetchall()
    return [
        {"student_id": r.student_id, "name": r.name,
         "status": r.status, "marked_at": str(r.marked_at)}
        for r in rows
    ]
