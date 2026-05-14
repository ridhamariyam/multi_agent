import chromadb
from chromadb.config import Settings as ChromaSettings
from functools import lru_cache
from config import settings
import structlog

logger = structlog.get_logger(__name__)

COLLECTION_SHARED_KNOWLEDGE = "shared_knowledge"
COLLECTION_PREFIX_WORKFLOW = "workflow_"


@lru_cache(maxsize=1)
def get_chroma_client() -> chromadb.ClientAPI:
    try:
        client = chromadb.HttpClient(
            host=settings.chroma_host,
            port=settings.chroma_port,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        client.heartbeat()
        logger.info("chroma_connected", mode="http", host=settings.chroma_host)
        return client
    except Exception:
        logger.warning("chroma_http_unavailable_using_embedded")
        return chromadb.PersistentClient(
            path=settings.chroma_persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False),
        )


def get_or_create_collection(name: str) -> chromadb.Collection:
    client = get_chroma_client()
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def workflow_collection_name(workflow_id: str) -> str:
    return f"{COLLECTION_PREFIX_WORKFLOW}{workflow_id.replace('-', '_')}"
