from __future__ import annotations
import base64
import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import EVENT_QR_SCAN


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + ("=" * (-len(value) % 4)))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _sign(payload: dict) -> str:
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{header_b64}.{payload_b64}".encode()
    signature = hmac.new(settings.QR_JWT_SECRET.encode(), signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}"


def decode_qr_token(token: str) -> dict:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        signing_input = f"{header_b64}.{payload_b64}".encode()
        expected = hmac.new(settings.QR_JWT_SECRET.encode(), signing_input, hashlib.sha256).digest()
        actual = _b64url_decode(signature_b64)
        if not hmac.compare_digest(expected, actual):
            raise ValueError("Invalid QR signature")
        payload = json.loads(_b64url_decode(payload_b64).decode())
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Malformed QR token") from exc

    if payload.get("typ") != "IRIS-LLM_QR":
        raise ValueError("Invalid QR token type")
    if int(payload.get("exp", 0)) < int(time.time()):
        raise ValueError("QR token expired")
    return payload


async def create_rotating_qr(db: AsyncSession, class_id: str) -> dict:
    now = int(time.time())
    expires_at = now + settings.QR_TOKEN_TTL_SECONDS
    session_id = str(uuid.uuid4())
    payload = {
        "typ": "IRIS-LLM_QR",
        "sid": session_id,
        "class_id": class_id,
        "iat": now,
        "exp": expires_at,
        "nonce": str(uuid.uuid4()),
    }
    token = _sign(payload)
    await db.execute(
        text("""
            INSERT INTO qr_sessions (session_id, class_id, token_hash, expires_at)
            VALUES (:session_id, :class_id, :token_hash, :expires_at)
        """),
        {
            "session_id": session_id,
            "class_id": class_id,
            "token_hash": _token_hash(token),
            "expires_at": datetime.fromtimestamp(expires_at),
        },
    )
    await db.commit()
    return {
        "token": token,
        "session_id": session_id,
        "class_id": class_id,
        "expires_at": expires_at,
        "ttl": settings.QR_TOKEN_TTL_SECONDS,
    }


async def verify_qr_for_student(db: AsyncSession, token: str, student_id: str) -> dict:
    payload = decode_qr_token(token)
    class_id = str(payload["class_id"])
    session_id = payload["sid"]

    session_result = await db.execute(
        text("""
            SELECT session_id
            FROM qr_sessions
            WHERE session_id = :session_id
              AND class_id = :class_id
              AND token_hash = :token_hash
              AND expires_at > NOW()
        """),
        {"session_id": session_id, "class_id": class_id, "token_hash": _token_hash(token)},
    )
    if not session_result.fetchone():
        raise ValueError("QR token expired or rotated")

    student_result = await db.execute(
        text("SELECT student_id FROM students WHERE student_id = :student_id AND class_id = :class_id"),
        {"student_id": student_id, "class_id": class_id},
    )
    if not student_result.fetchone():
        raise ValueError("Student is not enrolled in this class")

    duplicate_result = await db.execute(
        text("""
            SELECT qs.scan_id
            FROM qr_scans qs
            JOIN qr_sessions s ON s.session_id = qs.session_id
            WHERE s.class_id = :class_id
              AND qs.student_id = :student_id
              AND qs.verified = TRUE
              AND qs.consumed = TRUE
            LIMIT 1
        """),
        {"class_id": class_id, "student_id": student_id},
    )
    if duplicate_result.fetchone():
        raise ValueError("QR already consumed for this class")

    await db.execute(
        text("""
            INSERT INTO qr_scans (session_id, student_id, verified, consumed)
            VALUES (:session_id, :student_id, TRUE, TRUE)
        """),
        {"session_id": session_id, "student_id": student_id},
    )
    await db.execute(
        text("""
            INSERT INTO attendance_events (class_id, student_id, event_type, metadata)
            VALUES (:class_id, :student_id, :event_type, CAST(:metadata AS jsonb))
        """),
        {
            "class_id": class_id,
            "student_id": student_id,
            "event_type": EVENT_QR_SCAN,
            "metadata": json.dumps({"session_id": session_id}),
        },
    )
    await db.commit()
    return {"class_id": class_id, "session_id": session_id, "student_id": student_id}
