# Per-agent span data stored in Redis so FastAPI can read it from a separate process.
# Format matches OTEL span attributes; swap in a real exporter later if needed.
import json
import time
from typing import Optional
import structlog
import redis as sync_redis

from config import settings

logger = structlog.get_logger(__name__)

_TRACE_TTL = 86400  # 24 hours

_redis_client: sync_redis.Redis | None = None


def _get_redis() -> sync_redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = sync_redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


def record_span(
    workflow_id: str,
    agent: str,
    start_ms: int,
    end_ms: int,
    status: str,
    tokens: int = 0,
    cost_usd: float = 0.0,
    model: Optional[str] = None,
    iteration: Optional[int] = None,
) -> None:
    try:
        r = _get_redis()
        span = {
            "agent": agent,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "duration_ms": end_ms - start_ms,
            "status": status,
            "tokens": tokens,
            "cost_usd": cost_usd,
            "model": model,
            "iteration": iteration,
        }
        r.rpush(f"trace:{workflow_id}", json.dumps(span))
        r.expire(f"trace:{workflow_id}", _TRACE_TTL)
    except Exception as e:
        logger.warning("trace_record_failed", workflow_id=workflow_id, agent=agent, error=str(e))


def get_trace(workflow_id: str) -> list[dict]:
    try:
        r = _get_redis()
        raw = r.lrange(f"trace:{workflow_id}", 0, -1)
        return [json.loads(s) for s in raw]
    except Exception as e:
        logger.warning("trace_fetch_failed", workflow_id=workflow_id, error=str(e))
        return []
