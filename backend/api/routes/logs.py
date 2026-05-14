import asyncio
import json
from typing import AsyncGenerator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
import redis.asyncio as aioredis
import structlog

from config import settings
from tasks.workflow_tasks import load_workflow_state
from models.schemas import WorkflowStatus

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/logs/{workflow_id}/history")
async def get_log_history(workflow_id: str) -> list[dict]:
    """Return stored logs as JSON — used by the Streamlit frontend for polling."""
    state = load_workflow_state(workflow_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")

    return [
        {
            "agent": log.agent.value,
            "status": log.status.value,
            "message": log.message,
            "timestamp": log.timestamp.isoformat(),
            "tokens_used": log.tokens_used,
            "model_used": log.model_used,
            "duration_ms": log.duration_ms,
            "cost_usd": log.cost_usd,
            "iteration": log.iteration,
        }
        for log in (state.agent_logs or [])
    ]


async def _stream_logs(workflow_id: str, request: Request) -> AsyncGenerator[str, None]:
    # Send stored logs first (catch-up for late subscribers)
    state = load_workflow_state(workflow_id)
    if state:
        for log in (state.agent_logs or []):
            event = {
                "type": "agent_event",
                "agent": log.agent.value,
                "status": log.status.value,
                "message": log.message,
                "timestamp": log.timestamp.isoformat(),
                "tokens_used": log.tokens_used,
                "duration_ms": log.duration_ms,
            }
            yield f"data: {json.dumps(event)}\n\n"

        if state.status in (WorkflowStatus.COMPLETED, WorkflowStatus.FAILED, WorkflowStatus.CANCELLED):
            yield f"data: {json.dumps({'type': 'done', 'status': state.status.value})}\n\n"
            return

    redis_client = aioredis.from_url(
        settings.redis_url,
        db=settings.redis_stream_db,
        decode_responses=True,
    )
    pubsub = redis_client.pubsub()
    channel = f"workflow_logs:{workflow_id}"
    await pubsub.subscribe(channel)

    try:
        while True:
            if await request.is_disconnected():
                break

            message = await asyncio.wait_for(
                pubsub.get_message(ignore_subscribe_messages=True), timeout=1.0
            )

            if message and message["type"] == "message":
                try:
                    data = json.loads(message["data"])
                    yield f"data: {json.dumps(data)}\n\n"
                    if data.get("type") == "done":
                        break
                except json.JSONDecodeError:
                    pass

            yield ": heartbeat\n\n"
            await asyncio.sleep(0)

    except asyncio.TimeoutError:
        pass
    except Exception as e:
        logger.warning("sse_error", workflow_id=workflow_id, error=str(e))
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
    finally:
        await pubsub.unsubscribe(channel)
        await pubsub.close()
        await redis_client.aclose()


@router.get("/logs/{workflow_id}")
async def stream_logs(workflow_id: str, request: Request) -> StreamingResponse:
    state = load_workflow_state(workflow_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")

    return StreamingResponse(
        _stream_logs(workflow_id, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )
