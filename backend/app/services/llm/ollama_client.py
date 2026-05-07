from __future__ import annotations
# FIX Flaw 8: Uses httpx.AsyncClient — never blocks event loop.
# FIX: asyncio.Semaphore(1) — one inference at a time on local Mac.
# FIX: JSON repair using json-repair library (handles nested braces correctly).
# FIX: Schema key validation — catches nested-object-where-string-expected.
# FIX: Deterministic fallback — frontend always gets valid schema shape.

import json
import logging
import asyncio
import httpx
from json_repair import repair_json
from app.core.config import settings

logger = logging.getLogger(__name__)

# CRITICAL: One inference at a time. MacBook chokes on concurrent Mistral calls.
OLLAMA_SEMAPHORE = asyncio.Semaphore(1)

INSIGHT_SCHEMA = {"summary": str, "detected_anomaly": str, "recommendation": str, "confidence": str}
REPORT_SCHEMA = {"report_title": str, "key_findings": list, "recommendations": list}


def _safe_fallback(schema: dict) -> dict:
    """Always returns a valid response shape — frontend never crashes."""
    result = {}
    for key, expected_type in schema.items():
        if expected_type == str:
            result[key] = "AI analysis temporarily unavailable. Refer to analytics panel."
        elif expected_type == list:
            result[key] = ["Data unavailable"]
        elif expected_type == dict:
            result[key] = {}
    if "confidence" in result:
        result["confidence"] = "LOW"
    return result


def _parse_and_validate(raw_text: str, schema: dict) -> dict | None:
    """
    FIX: Uses json-repair library for robust extraction.
    Then validates every key matches expected type.
    """
    if not raw_text or not raw_text.strip():
        return None

    try:
        repaired = repair_json(raw_text)
        parsed = json.loads(repaired)
    except Exception as e:
        logger.error(f"JSON repair+parse failed: {e} | Raw: {raw_text[:200]}")
        return None

    if not isinstance(parsed, dict):
        logger.error(f"Parsed result is not a dict: {type(parsed)}")
        return None

    # Validate each key type — catches nested-object-where-string-expected
    for key, expected_type in schema.items():
        if key not in parsed:
            logger.warning(f"Missing schema key: {key}")
            parsed[key] = _safe_fallback({key: expected_type})[key]
        elif not isinstance(parsed[key], expected_type):
            logger.warning(f"Type mismatch for '{key}': got {type(parsed[key])}, expected {expected_type}")
            if expected_type == str:
                parsed[key] = str(parsed[key])
            else:
                parsed[key] = _safe_fallback({key: expected_type})[key]

    return parsed


async def get_structured_insight(prompt: str, schema: dict = None) -> dict:
    if schema is None:
        schema = INSIGHT_SCHEMA

    payload = {
        "model": settings.OLLAMA_MODEL,
        "prompt": prompt,
        "format": "json",
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 350}
    }

    # Semaphore: prevents multiple concurrent Ollama calls on local hardware
    async with OLLAMA_SEMAPHORE:
        try:
            async with httpx.AsyncClient(timeout=40.0) as client:
                response = await client.post(settings.OLLAMA_URL, json=payload)
                response.raise_for_status()

                raw_text = response.json().get("response", "")
                logger.info(f"Ollama raw response length: {len(raw_text)} chars")

                parsed = _parse_and_validate(raw_text, schema)
                if parsed is None:
                    return _safe_fallback(schema)

                return parsed

        except httpx.TimeoutException:
            logger.error("Ollama timed out (40s)")
            return _safe_fallback(schema)
        except httpx.ConnectError:
            logger.error("Ollama not running — start with: ollama serve")
            return {**_safe_fallback(schema), "confidence": "LOW",
                    "summary": "AI service offline. Run: ollama serve"}
        except Exception as e:
            logger.error(f"Ollama call failed: {e}")
            return _safe_fallback(schema)


async def warmup_ollama() -> bool:
    """
    FIX: Proper await — ensures warmup completes before app is ready.
    Prevents 20-second freeze on first judge query.
    """
    logger.info("Warming up Ollama model...")
    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            payload = {"model": settings.OLLAMA_MODEL, "prompt": "Hi", "stream": False}
            response = await client.post(settings.OLLAMA_URL, json=payload)
            response.raise_for_status()
            logger.info("Ollama warmed up — model loaded into unified memory")
            return True
    except Exception as e:
        logger.warning(f"Ollama warmup failed (first query will be slow): {e}")
        return False
