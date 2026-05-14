from typing import Optional
import hashlib
import json
import structlog
from openai import AsyncOpenAI

from config import settings
from .chromadb_client import (
    get_or_create_collection,
    workflow_collection_name,
    COLLECTION_SHARED_KNOWLEDGE,
)

logger = structlog.get_logger(__name__)

_embed_client = AsyncOpenAI(
    api_key=settings.openai_api_key,
    base_url=settings.openai_base_url,
)

EMBED_MODEL = "text-embedding-3-small"
MAX_RESULTS = 5


async def _embed(text: str) -> list[float]:
    resp = await _embed_client.embeddings.create(
        model=EMBED_MODEL,
        input=text[:8000],
    )
    return resp.data[0].embedding


def _doc_id(content: str) -> str:
    return hashlib.md5(content.encode()).hexdigest()


async def store_memory(
    content: str,
    metadata: dict,
    workflow_id: Optional[str] = None,
) -> None:
    embedding = await _embed(content)
    doc_id = _doc_id(content)

    for collection_name in [COLLECTION_SHARED_KNOWLEDGE, *([workflow_collection_name(workflow_id)] if workflow_id else [])]:
        col = get_or_create_collection(collection_name)
        try:
            col.upsert(
                ids=[doc_id],
                embeddings=[embedding],
                documents=[content],
                metadatas=[{k: str(v) for k, v in metadata.items()}],
            )
        except Exception as e:
            logger.warning("memory_store_failed", collection=collection_name, error=str(e))

    logger.debug("memory_stored", workflow_id=workflow_id, chars=len(content))


async def retrieve_memory(
    query: str,
    workflow_id: Optional[str] = None,
    n_results: int = MAX_RESULTS,
) -> str:
    embedding = await _embed(query)
    results: list[str] = []

    collection_names = [COLLECTION_SHARED_KNOWLEDGE]
    if workflow_id:
        collection_names.insert(0, workflow_collection_name(workflow_id))

    seen_ids: set[str] = set()

    for col_name in collection_names:
        try:
            col = get_or_create_collection(col_name)
            count = col.count()
            if count == 0:
                continue
            query_result = col.query(
                query_embeddings=[embedding],
                n_results=min(n_results, count),
                include=["documents", "distances"],
            )
            docs = query_result.get("documents", [[]])[0]
            distances = query_result.get("distances", [[]])[0]
            ids = query_result.get("ids", [[]])[0]

            for doc_id, doc, dist in zip(ids, docs, distances):
                if doc_id not in seen_ids and dist < 0.5:  # cosine similarity threshold
                    seen_ids.add(doc_id)
                    results.append(f"[Relevance: {1 - dist:.2f}] {doc}")
        except Exception as e:
            logger.warning("memory_retrieve_failed", collection=col_name, error=str(e))

    if not results:
        return "No relevant prior context found."

    context = "=== Relevant Prior Context ===\n" + "\n\n".join(results[:n_results])
    logger.debug("memory_retrieved", workflow_id=workflow_id, chunks=len(results))
    return context


async def store_workflow_artifacts(workflow_id: str, state: dict) -> None:
    artifacts = [
        ("research", state.get("research_output")),
        ("strategy", state.get("strategy_output")),
        ("execution_plan", state.get("planner_output")),
    ]
    bi = state.get("business_input", {})
    base_meta = {
        "workflow_id": workflow_id,
        "industry": getattr(bi, "company_description", "")[:100] if hasattr(bi, "company_description") else "",
    }

    for artifact_type, artifact in artifacts:
        if artifact is None:
            continue
        content = json.dumps(artifact.model_dump() if hasattr(artifact, "model_dump") else artifact, indent=2)
        await store_memory(
            content=f"[{artifact_type.upper()}] {content}",
            metadata={**base_meta, "type": artifact_type},
            workflow_id=workflow_id,
        )
