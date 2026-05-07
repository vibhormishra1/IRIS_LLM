from __future__ import annotations
# FIX: Normalized cache key — "Summary" and "summary " hit same bucket.
# FIX: Short-circuit if no data AND no context — prevent hallucination.
# FIX: Role injected from dependency, never from payload.

import hashlib
import logging
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from cachetools import TTLCache

from app.core.database import get_db
from app.core.dependencies import get_current_user, MockUser
from app.services.llm.function_router import router_instance
from app.services.rag.chroma_manager import retrieve_context
from app.services.llm.ollama_client import get_structured_insight
from app.services.rag.prompt_builder import build_insights_prompt
from app.services.rag.insight_generator import generate_class_insight, generate_student_insight
from app.services.analytics.sentiment import analyze_feedback

router = APIRouter()
logger = logging.getLogger(__name__)

# TTL cache: 5 minutes, max 100 entries — prevents hammering ChromaDB during repeated demo clicks
rag_cache: TTLCache = TTLCache(maxsize=100, ttl=300)

INSIGHT_SCHEMA = {"summary": str, "detected_anomaly": str, "recommendation": str, "confidence": str}


class AssistantQuery(BaseModel):
    query: str
    class_id: str


class FeedbackPayload(BaseModel):
    user_id: str
    role: str
    text: str


class ChatQuery(BaseModel):
    query: str
    class_id: str


@router.post("/assistant")
async def intelligence_assistant(
    payload: AssistantQuery,
    db: AsyncSession = Depends(get_db),
    current_user: MockUser = Depends(get_current_user)
):
    """
    Main AI assistant endpoint.
    Flow: intent classify -> SQL truth -> RAG context -> LLM narration
    """
    # 1. Intent classification (weighted keyword scoring)
    intent = router_instance.classify_intent(payload.query)

    # 2. Execute deterministic SQL function
    try:
        sql_data = await router_instance.execute_function(
            intent=intent,
            db=db,
            class_id=payload.class_id,
            user_id=current_user.user_id,
            role=current_user.role
        )
    except Exception as e:
        logger.error(f"SQL execution failed: {e}")
        sql_data = {"error": str(e)}

    # Validate sql_data properly
    structured_data_used = (
        sql_data is not None
        and "error" not in sql_data
        and len(sql_data) > 0
    )

    # 3. RAG retrieval with TTL cache
    normalized_query = router_instance.normalize_query(payload.query)
    cache_key = hashlib.md5(f"{payload.class_id}_{normalized_query}".encode()).hexdigest()

    if cache_key in rag_cache:
        chroma_context = rag_cache[cache_key]
        logger.info("RAG cache hit")
    else:
        raw_context = retrieve_context(
            payload.query,
            n_results=2,
            class_id=payload.class_id
        )
        chroma_context = raw_context[:1200]
        rag_cache[cache_key] = chroma_context

    # Short-circuit — if no SQL data AND no historical context, refuse to hallucinate
    no_context = (
        not chroma_context
        or chroma_context in ["No historical attendance context available.",
                               "Context retrieval temporarily unavailable."]
    )
    if not structured_data_used and no_context:
        return {
            "intent_detected": intent,
            "structured_data_used": False,
            "ai_insight": {
                "summary": "I do not have access to data for this query.",
                "detected_anomaly": "None",
                "recommendation": "Try asking about class attendance percentage or anomalies.",
                "confidence": "LOW"
            }
        }

    # 4. Build grounded prompt and call LLM
    prompt = build_insights_prompt(payload.query, intent, sql_data, chroma_context)
    insight = await get_structured_insight(prompt, schema=INSIGHT_SCHEMA)

    return {
        "intent_detected": intent,
        "structured_data_used": structured_data_used,
        "ai_insight": insight
    }


@router.get("/class/{class_id}")
async def get_class_insights(class_id: str, db: AsyncSession = Depends(get_db)):
    """Dashboard: auto-generated class insight panel."""
    return {"class_id": class_id, "insight": await generate_class_insight(db, class_id)}


@router.get("/student/{student_id}/{class_id}")
async def get_student_insights(
    student_id: str, class_id: str, db: AsyncSession = Depends(get_db)
):
    """Student dashboard: personal attendance insight."""
    return {
        "student_id": student_id,
        "class_id": class_id,
        "insight": await generate_student_insight(db, student_id, class_id)
    }


@router.post("/feedback")
async def submit_feedback(payload: FeedbackPayload, db: AsyncSession = Depends(get_db)):
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Feedback text cannot be empty")

    sentiment_result = analyze_feedback(payload.text)
    await db.execute(
        text("""
            INSERT INTO feedback (user_id, role, text, sentiment, score)
            VALUES (:uid, :role, :text, :sentiment, :score)
        """),
        {
            "uid": payload.user_id, "role": payload.role,
            "text": payload.text, "sentiment": sentiment_result["sentiment"],
            "score": sentiment_result["score"]
        }
    )
    await db.commit()
    return {"status": "recorded", **sentiment_result}


@router.post("/chat")
async def attendance_chatbot(payload: ChatQuery):
    """
    Domain-restricted chatbot. Answers ONLY from ChromaDB context.
    If no context exists, refuses to hallucinate.
    """
    CHAT_SCHEMA = {"reply": str, "confidence": str}

    normalized = router_instance.normalize_query(payload.query)
    cache_key = hashlib.md5(f"chat_{payload.class_id}_{normalized}".encode()).hexdigest()

    if cache_key in rag_cache:
        context = rag_cache[cache_key]
    else:
        context = retrieve_context(payload.query, n_results=2, class_id=payload.class_id)
        context = context[:1200]
        rag_cache[cache_key] = context

    if context in ["No historical attendance context available.",
                   "Context retrieval temporarily unavailable."]:
        return {
            "reply": "I do not have access to that information.",
            "confidence": "LOW"
        }

    prompt = f"""You are the IRIS-LLM Administrative Assistant for class {payload.class_id}.
Answer the faculty's question using ONLY the context below.
If the answer is not in context, say: "I do not have access to that information."

CONTEXT:
{context}

QUESTION: {payload.query}

Output ONLY valid JSON:
{{"reply": "your answer", "confidence": "HIGH or LOW"}}"""

    return await get_structured_insight(prompt, schema=CHAT_SCHEMA)
