from __future__ import annotations
# FIX: Weighted keyword scoring (not regex) — handles typos, partial queries.
# FIX: Query normalization before hash — "Summary" and "summary " hit same cache entry.
# FIX: Role enforcement happens here, not in LLM.

import logging
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.services.analytics import aggregator, anomaly_detector

logger = logging.getLogger(__name__)


class IntentRouter:
    """
    Keyword-scored intent classifier. More robust than regex for live demos.
    Multiple keywords match = highest score wins.
    """

    WEIGHTED_BUCKETS = {
        "CLASS_SUMMARY": {
            "summary": 2, "overview": 2, "attendance": 1, "performance": 1,
            "health": 1, "insights": 1, "status": 1, "how": 1
        },
        "RISK_ANALYSIS": {
            "risk": 3, "danger": 2, "failing": 2, "short": 1, "below": 2,
            "intervention": 2, "action": 1, "low": 1, "critical": 2
        },
        "ANOMALY": {
            "drop": 2, "dip": 2, "unusual": 2, "anomaly": 3, "why": 1,
            "sudden": 2, "changed": 1, "different": 1, "fell": 2
        },
        "WEEKLY_TREND": {
            "trend": 3, "week": 2, "compare": 2, "pattern": 2,
            "history": 2, "over time": 3, "recently": 1, "weekly": 3
        },
        "FALLBACK_VERIFICATION": {
            "qr": 3, "backup": 3, "fallback": 3, "recovery": 2, "verification": 1
        },
        "LOW_CONFIDENCE_CASES": {
            "uncertain": 3, "weak recognition": 3, "low confidence": 3,
            "missed detection": 3, "missed": 1
        },
        "ATTENDANCE_CONFLICT": {
            "mismatch": 3, "conflict": 3, "disputed": 3, "anomaly": 1
        }
    }

    def classify_intent(self, query: str) -> str:
        normalized = query.strip().lower()
        scores = {intent: 0 for intent in self.WEIGHTED_BUCKETS}

        for intent, keyword_weights in self.WEIGHTED_BUCKETS.items():
            for keyword, weight in keyword_weights.items():
                if keyword in normalized:
                    scores[intent] += weight

        best_intent = max(scores, key=scores.get)

        if scores[best_intent] == 0:
            logger.info(f"No keyword match for: '{query}' -> GENERAL_RAG")
            return "GENERAL_RAG"

        logger.info(f"Intent classified: {best_intent} (score={scores[best_intent]}) for '{query}'")
        return best_intent

    @staticmethod
    def normalize_query(query: str) -> str:
        """For cache key generation — deterministic regardless of whitespace/case."""
        return query.strip().lower()

    async def execute_function(
        self,
        intent: str,
        db: AsyncSession,
        class_id: str,
        user_id: str,
        role: str
    ) -> dict:
        """
        Execute mapped SQL function. Role enforced here — LLM never sees raw role logic.
        """
        # STUDENT: always scoped to own data only
        if role == "STUDENT":
            stats = await aggregator.get_student_attendance_stats(db, user_id, class_id)
            return {"student_data": stats, "_scope": "STUDENT"}

        # FACULTY: full class access by intent
        if intent == "CLASS_SUMMARY":
            return {"class_stats": await aggregator.get_class_attendance_stats(db, class_id, days=14)}

        elif intent == "RISK_ANALYSIS":
            at_risk = await anomaly_detector.detect_at_risk_students(db, class_id)
            return {"at_risk_students": at_risk, "count": len(at_risk)}

        elif intent == "ANOMALY":
            return {
                "consecutive_absences": await anomaly_detector.detect_consecutive_absences(db, class_id),
                "weekly_drop": await anomaly_detector.detect_weekly_drop(db, class_id)
            }

        elif intent == "WEEKLY_TREND":
            return {"weekly_trends": await aggregator.get_weekly_breakdown(db, class_id)}

        elif intent == "FALLBACK_VERIFICATION":
            result = await db.execute(
                text("""
                    SELECT
                        COUNT(*) FILTER (WHERE resolution_source = 'HYBRID_RECONCILED') AS recovered,
                        COUNT(*) FILTER (WHERE qr_verified = TRUE) AS qr_verified,
                        COUNT(*) AS total
                    FROM daily_attendance
                    WHERE class_id = :class_id
                """),
                {"class_id": class_id}
            )
            row = result.fetchone()
            return {
                "fallback_verification": {
                    "hybrid_recovered": row.recovered or 0,
                    "qr_verified": row.qr_verified or 0,
                    "total_records": row.total or 0,
                }
            }

        elif intent == "LOW_CONFIDENCE_CASES":
            result = await db.execute(
                text("""
                    SELECT student_id, ai_confidence, qr_verified, status, resolution_source
                    FROM daily_attendance
                    WHERE class_id = :class_id
                      AND ai_confidence = 'LOW'
                    ORDER BY marked_at DESC
                    LIMIT 50
                """),
                {"class_id": class_id}
            )
            return {"low_confidence_cases": [dict(row._mapping) for row in result.fetchall()]}

        elif intent == "ATTENDANCE_CONFLICT":
            result = await db.execute(
                text("""
                    SELECT student_id, anomaly_type, severity, details, created_at
                    FROM anomaly_logs
                    WHERE class_id = :class_id
                    ORDER BY created_at DESC
                    LIMIT 50
                """),
                {"class_id": class_id}
            )
            return {"attendance_conflicts": [dict(row._mapping) for row in result.fetchall()]}

        elif intent == "GENERAL_RAG":
            return {}

        return {}


router_instance = IntentRouter()
