import structlog
import logging
import sys
import json
import time
import redis as sync_redis
from typing import Optional

from config import settings

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
    logger_factory=structlog.PrintLoggerFactory(sys.stdout),
)


def get_logger(name: str):
    return structlog.get_logger(name)


class Publisher:
    def __init__(self):
        self._redis: Optional[sync_redis.Redis] = None

    def _get_client(self) -> sync_redis.Redis:
        if self._redis is None:
            self._redis = sync_redis.from_url(
                settings.redis_url,
                db=settings.redis_stream_db,
                decode_responses=True,
            )
        return self._redis

    def publish(
        self,
        workflow_id: str,
        agent: str,
        status: str,
        message: str,
        tokens: Optional[int] = None,
        model: Optional[str] = None,
        duration_ms: Optional[int] = None,
        cost_usd: Optional[float] = None,
        **extra,
    ) -> None:
        event = {
            "type": "agent_event",
            "workflow_id": workflow_id,
            "agent": agent,
            "status": status,
            "message": message,
            "timestamp": time.time(),
        }
        if tokens:
            event["tokens"] = tokens
        if model:
            event["model"] = model
        if duration_ms:
            event["duration_ms"] = duration_ms
        if cost_usd:
            event["cost_usd"] = cost_usd
        event.update(extra)

        try:
            channel = f"workflow_logs:{workflow_id}"
            self._get_client().publish(channel, json.dumps(event))
        except Exception as e:
            structlog.get_logger(__name__).warning("publish_failed", error=str(e))

    def publish_workflow_status(self, workflow_id: str, status: str, progress: float) -> None:
        self.publish(
            workflow_id=workflow_id,
            agent="system",
            status=status,
            message=f"Workflow {status}",
            progress=progress,
        )

    def publish_done(self, workflow_id: str) -> None:
        try:
            event = json.dumps({"type": "done", "workflow_id": workflow_id})
            channel = f"workflow_logs:{workflow_id}"
            self._get_client().publish(channel, event)
        except Exception as e:
            structlog.get_logger(__name__).warning("publish_done_failed", error=str(e))


_publisher: Optional[Publisher] = None


def get_publisher() -> Publisher:
    global _publisher
    if _publisher is None:
        _publisher = Publisher()
    return _publisher
