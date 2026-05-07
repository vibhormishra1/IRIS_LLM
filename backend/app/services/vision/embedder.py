from __future__ import annotations
# FIX Flaw 1: Always writes to temp file — DeepFace numpy behavior is version-inconsistent.
# FIX: detector_backend="skip" because we already cropped; avoids double detection.

import cv2
import os
import tempfile
import logging
import numpy as np
from deepface import DeepFace

logger = logging.getLogger(__name__)


def get_embedding(face_crop: np.ndarray) -> list[float] | None:
    """
    Converts face crop to 512-dim FaceNet512 embedding via temp file.
    Returns list[float] or None.
    """
    if face_crop is None or face_crop.size == 0:
        return None

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp_path = tmp.name
            cv2.imwrite(tmp_path, face_crop)

        result = DeepFace.represent(
            img_path=tmp_path,
            model_name="Facenet512",
            enforce_detection=False,
            detector_backend="skip"
        )

        if not result or len(result) == 0:
            return None

        embedding = result[0].get("embedding")
        if embedding is None or len(embedding) != 512:
            logger.warning("Malformed embedding from DeepFace")
            return None

        return embedding

    except Exception as e:
        logger.error(f"Embedding failed: {e}")
        return None
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


def normalize_embedding(embedding: list[float]) -> np.ndarray:
    """L2 normalize. Normalized vectors: dot product == cosine similarity."""
    vec = np.array(embedding, dtype=np.float32)
    norm = np.linalg.norm(vec)
    if norm == 0:
        return vec
    return vec / norm
