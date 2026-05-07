from __future__ import annotations
# FIX Flaw 12: This was COMPLETELY MISSING from all previous AI outputs.
# Without this, no student can ever be enrolled. Detection always fails.

import logging
import numpy as np
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.services.vision.embedder import get_embedding
from app.services.vision.embedding_cache import reload_single_student
from app.core.constants import ANGLE_TYPES

logger = logging.getLogger(__name__)


async def enroll_student_images(
    db: AsyncSession,
    student_id: str,
    images: dict[str, np.ndarray]
) -> dict:
    """
    Takes face images per angle, generates embeddings, stores in DB, hot-reloads cache.
    
    Args:
        images: { "front": ndarray, "left": ndarray, ... }
    Returns:
        { "enrolled": int, "failed": int, "angles": list }
    """
    enrolled = 0
    failed = 0
    enrolled_embeddings = []
    enrolled_angles = []

    for angle_type, img_array in images.items():
        if angle_type not in ANGLE_TYPES:
            logger.warning(f"Unknown angle type: {angle_type}")
            continue

        embedding = get_embedding(img_array)
        if embedding is None:
            failed += 1
            continue

        embedding_str = "[" + ",".join(f"{x:.8f}" for x in embedding) + "]"

        await db.execute(
            text("""
                INSERT INTO student_embeddings (student_id, embedding, angle_type)
                VALUES (:student_id, CAST(:embedding AS vector), :angle_type)
                ON CONFLICT DO NOTHING
            """),
            {"student_id": student_id, "embedding": embedding_str, "angle_type": angle_type}
        )

        enrolled_embeddings.append(embedding)
        enrolled_angles.append(angle_type)
        enrolled += 1

    await db.commit()

    # Hot-reload cache immediately — no server restart
    if enrolled_embeddings:
        reload_single_student(student_id, enrolled_embeddings)

    logger.info(f"Enrolled {student_id}: {enrolled} angles, {failed} failures")
    return {"enrolled": enrolled, "failed": failed, "angles": enrolled_angles}


async def load_all_embeddings_to_cache(db: AsyncSession) -> int:
    """Called at server startup. Loads all DB embeddings into RAM cache."""
    from app.services.vision.embedding_cache import load_cache

    result = await db.execute(
        text("SELECT student_id, embedding::text FROM student_embeddings")
    )
    rows = result.fetchall()

    if not rows:
        logger.warning("No embeddings in DB. Enroll students before running scans.")
        return 0

    embeddings_data = []
    for row in rows:
        student_id = row[0]
        raw = row[1].strip("[]").split(",")
        try:
            embedding = [float(x) for x in raw]
            embeddings_data.append({"student_id": student_id, "embedding": embedding})
        except ValueError as e:
            logger.error(f"Parse failed for {student_id}: {e}")
            continue

    load_cache(embeddings_data)
    unique = len(set(r["student_id"] for r in embeddings_data))
    logger.info(f"Startup cache: {len(embeddings_data)} embeddings for {unique} students")
    return len(embeddings_data)
