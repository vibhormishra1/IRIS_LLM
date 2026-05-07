from __future__ import annotations
# FIX Flaw 2: Uses detect_faces() (bounding boxes) NOT extract_faces() — they are NOT interchangeable.
# FIX: Scales bounding boxes back after resizing for detection.
# FIX: Saves debug crops for post-demo inspection.

import cv2
import os
import logging
import numpy as np
from retinaface import RetinaFace
from app.core.config import settings

logger = logging.getLogger(__name__)
os.makedirs(settings.DEBUG_CROPS_DIR, exist_ok=True)


def detect_and_crop_faces(frame: np.ndarray, session_id: str) -> list[np.ndarray]:
    """
    Detects all faces in a classroom frame.
    Returns list of cropped face numpy arrays (BGR).
    """
    if frame is None or frame.size == 0:
        logger.warning("detect_and_crop_faces: received empty frame")
        return []

    scale = settings.RESIZE_SCALE
    h, w = frame.shape[:2]
    small = cv2.resize(frame, (int(w * scale), int(h * scale)))

    try:
        # detect_faces returns dict like:
        # { "face_1": { "facial_area": [x1,y1,x2,y2], "score": 0.99, ... } }
        detections = RetinaFace.detect_faces(small)
    except Exception as e:
        logger.error(f"RetinaFace failed: {e}")
        return []

    # RetinaFace returns tuple (empty) or dict — handle both
    if not detections or not isinstance(detections, dict):
        logger.info("No faces detected in frame")
        return []

    inv_scale = 1.0 / scale
    cropped_faces = []
    face_entries = list(detections.items())[:settings.MAX_FACES_PER_FRAME]

    for idx, (key, face_data) in enumerate(face_entries):
        try:
            area = face_data.get("facial_area")
            if area is None:
                continue

            # Scale back to original resolution
            x1 = max(0, int(area[0] * inv_scale))
            y1 = max(0, int(area[1] * inv_scale))
            x2 = min(w, int(area[2] * inv_scale))
            y2 = min(h, int(area[3] * inv_scale))

            if x2 <= x1 or y2 <= y1:
                continue

            crop = frame[y1:y2, x1:x2]
            if crop.size == 0 or crop.shape[0] < 20 or crop.shape[1] < 20:
                continue

            cropped_faces.append(crop)

            debug_path = os.path.join(settings.DEBUG_CROPS_DIR, f"{session_id}_face_{idx}.jpg")
            cv2.imwrite(debug_path, crop)

        except Exception as e:
            logger.warning(f"Crop error face {idx}: {e}")
            continue

    logger.info(f"Detected {len(cropped_faces)} valid face crops")
    return cropped_faces
