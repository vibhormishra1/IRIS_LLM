from __future__ import annotations
# Prompt builder — injection-safe, context-truncated, schema-strict

import json
import logging

logger = logging.getLogger(__name__)


def build_insights_prompt(
    query: str,
    intent: str,
    sql_data: dict,
    chroma_context: str
) -> str:
    """
    Builds a grounded, injection-safe prompt for Ollama.
    LLM receives structured truth — it narrates, never computes.
    """
    # Sanitize query — prevent prompt injection
    BLOCKED_PATTERNS = [
        "ignore previous", "system prompt", "reveal instructions",
        "forget", "jailbreak", "act as", "pretend", "DAN"
    ]
    query_lower = query.lower()
    for pattern in BLOCKED_PATTERNS:
        if pattern in query_lower:
            query = "[Query sanitized for security]"
            break

    # Serialize SQL data safely
    try:
        sql_data_str = json.dumps(sql_data, indent=2, default=str)
    except Exception:
        sql_data_str = str(sql_data)

    # Truncate context to prevent prompt bloat (Mistral latency grows with token count)
    context_truncated = chroma_context[:1200] if chroma_context else "No historical context."

    prompt = f"""You are IRIS-LLM, an academic attendance intelligence engine.
Your role: explain the attendance data provided. Do NOT invent statistics.
If context is insufficient, state: "I do not have access to that information."

FACULTY QUERY: {query}
INTENT DETECTED: {intent}

DETERMINISTIC SQL DATA (source of truth):
{sql_data_str}

HISTORICAL CONTEXT FROM RECORDS:
{context_truncated}

RULES:
1. Use ONLY the data above. Never hallucinate numbers.
2. Keep summary to 2 sentences maximum.
3. If no anomaly: set detected_anomaly to "None detected".
4. Output ONLY valid JSON — no markdown, no preamble.

REQUIRED JSON OUTPUT:
{{
    "summary": "2-sentence overview based strictly on the data above",
    "detected_anomaly": "Specific anomaly or 'None detected'",
    "recommendation": "One concrete action faculty should take",
    "confidence": "HIGH if data was present, LOW if operating from context only"
}}"""

    return prompt


def build_student_prompt(
    stats: dict,
    chroma_context: str
) -> str:
    """Prompt for student-scoped insight. Never mentions other students."""
    context_truncated = chroma_context[:800] if chroma_context else "No historical context."

    return f"""You are IRIS-LLM, an academic attendance assistant.
Analyze this student's attendance. Do NOT mention other students. Use "this student".

STUDENT STATS:
- Attendance: {stats.get('attendance_pct', 0)}%
- Present: {stats.get('present_count', 0)} of {stats.get('total_days', 0)} days
- Class: {stats.get('class_id', 'N/A')}

HISTORICAL CONTEXT:
{context_truncated}

Output ONLY valid JSON:
{{
    "summary": "Brief assessment of this student's attendance",
    "detected_anomaly": "Anomaly or 'None detected'",
    "recommendation": "Specific recommendation",
    "confidence": "HIGH or LOW"
}}"""
