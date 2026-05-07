from __future__ import annotations
import numpy as np
import logging
from app.services.vision.embedder import get_embedding, normalize_embedding
from app.services.vision.embedding_cache import get_cache
from app.core.config import settings

logger = logging.getLogger(__name__)


def cosine_similarity(v1: np.ndarray, v2: np.ndarray) -> float:
    """Both vectors must be L2-normalized. dot product == cosine similarity."""
    return float(np.dot(v1, v2))


def match_face(face_crop) -> dict | None:
    """Match one face crop against all cached embeddings. Returns best match or None."""
    embedding_raw = get_embedding(face_crop)
    if embedding_raw is None:
        return None

    target = normalize_embedding(embedding_raw)
    cache = get_cache()

    if not cache:
        logger.warning("Cache empty — enroll students first")
        return None

    best_id: str | None = None
    best_score: float = -1.0

    for student_id, stored_embeddings in cache.items():
        for stored_emb in stored_embeddings:
            score = cosine_similarity(target, stored_emb)
            if score > best_score:
                best_score = score
                best_id = student_id

    if best_score >= settings.COSINE_THRESHOLD:
        return {"student_id": best_id, "confidence": round(best_score, 4)}
    return None


def match_faces_in_frame(face_crops: list) -> list[dict]:
    """
    Match all crops in a frame. Deduplicate by student_id (keep highest confidence).
    FIX: Same student cannot appear twice in one result set.
    """
    seen: dict[str, dict] = {}
    for crop in face_crops:
        match = match_face(crop)
        if match is None:
            continue
        sid = match["student_id"]
        if sid not in seen or match["confidence"] > seen[sid]["confidence"]:
            seen[sid] = match

    results = list(seen.values())
    logger.info(f"Matched {len(results)} unique students in frame")
    return results
