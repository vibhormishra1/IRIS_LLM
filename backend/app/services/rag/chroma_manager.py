from __future__ import annotations
# FIX Flaw 7: Absolute path from config — no relative path bugs when uvicorn is run from project root.

import logging
import chromadb
from chromadb.config import Settings as ChromaSettings
from app.core.config import settings

logger = logging.getLogger(__name__)

_client = None
_collection = None


def get_chroma_collection():
    global _client, _collection
    if _collection is not None:
        return _collection

    _client = chromadb.PersistentClient(
        path=settings.CHROMA_DB_PATH,
        settings=ChromaSettings(anonymized_telemetry=False)
    )
    _collection = _client.get_or_create_collection(
        name="attendance_snapshots",
        metadata={"hnsw:space": "cosine"}
    )
    logger.info(f"ChromaDB initialized at {settings.CHROMA_DB_PATH}")
    return _collection


def store_snapshot(text: str, metadata: dict, doc_id: str) -> None:
    collection = get_chroma_collection()
    try:
        collection.upsert(documents=[text], metadatas=[metadata], ids=[doc_id])
        logger.info(f"ChromaDB upsert: {doc_id}")
    except Exception as e:
        logger.error(f"ChromaDB store failed: {e}")


def retrieve_context(
    query: str,
    n_results: int = 2,
    class_id: str | None = None
) -> str:
    """
    FIX: Always filter by class_id in metadata to prevent CS101 getting ME101 snapshots.
    FIX: Hard cap n_results=2 to control prompt length.
    """
    collection = get_chroma_collection()
    try:
        where = {"class_id": class_id} if class_id else None
        results = collection.query(
            query_texts=[query],
            n_results=min(n_results, 2),  # Hard cap
            where=where
        )
        docs = results.get("documents", [[]])[0]
        if not docs:
            return "No historical attendance context available."
        return " | ".join(docs)
    except Exception as e:
        logger.error(f"ChromaDB retrieval failed: {e}")
        return "Context retrieval temporarily unavailable."
