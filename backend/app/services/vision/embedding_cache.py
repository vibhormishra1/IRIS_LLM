from __future__ import annotations
# FIX Flaw 3: Cache supports hot-reload after enrollment (no server restart needed).
# Structure: { student_id: [normalized_np_array, ...] }

import logging
import numpy as np
from app.services.vision.embedder import normalize_embedding

logger = logging.getLogger(__name__)

_cache: dict[str, list[np.ndarray]] = {}


def load_cache(embeddings_from_db: list[dict]) -> None:
    """
    Called at startup and after bulk enrollment.
    embeddings_from_db: [{ "student_id": str, "embedding": list[float] }, ...]
    """
    global _cache
    _cache.clear()
    for row in embeddings_from_db:
        sid = row["student_id"]
        emb = normalize_embedding(row["embedding"])
        if sid not in _cache:
            _cache[sid] = []
        _cache[sid].append(emb)
    logger.info(f"Cache loaded: {len(_cache)} students, "
                f"{sum(len(v) for v in _cache.values())} embeddings")


def reload_single_student(student_id: str, new_embeddings: list[list[float]]) -> None:
    """Hot-reload for single student after enrollment — no restart needed."""
    _cache[student_id] = [normalize_embedding(e) for e in new_embeddings]
    logger.info(f"Cache hot-reloaded: {student_id} ({len(_cache[student_id])} embeddings)")


def get_cache() -> dict[str, list[np.ndarray]]:
    return _cache


def cache_size() -> int:
    return len(_cache)
