from __future__ import annotations
# FIX Flaw 11: asyncio.run_in_executor — SMTP never blocks the event loop.
# smtplib is synchronous; blocking inside async route freezes everything for 2-5s.

import smtplib
import logging
import asyncio
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.core.config import settings

logger = logging.getLogger(__name__)


def _send_email_sync(to_address: str, subject: str, body: str) -> bool:
    if not settings.EMAIL_ENABLED:
        logger.info(f"EMAIL DISABLED — simulating: '{subject}' -> {to_address}")
        return True

    if not settings.SYSTEM_EMAIL or not settings.SYSTEM_EMAIL_APP_PASSWORD:
        logger.warning("Email credentials not configured")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"IRIS-LLM Attendance <{settings.SYSTEM_EMAIL}>"
        msg["To"] = to_address
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
            server.login(settings.SYSTEM_EMAIL, settings.SYSTEM_EMAIL_APP_PASSWORD)
            server.send_message(msg)

        logger.info(f"Email sent: {subject} -> {to_address}")
        return True

    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP auth failed — check Gmail App Password")
        return False
    except Exception as e:
        logger.error(f"Email send failed: {e}")
        return False


async def send_alert_email(to_address: str, subject: str, body: str) -> bool:
    """Non-blocking wrapper — runs SMTP in thread pool."""
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _send_email_sync, to_address, subject, body)
