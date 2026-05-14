import asyncio
import json
from datetime import datetime
from typing import Optional
import structlog
import redis as sync_redis

from celery_app import celery_app
from config import settings
from models.schemas import WorkflowState, WorkflowStatus, BusinessInput
from models.state import GraphState
from observability.logger import get_publisher

logger = structlog.get_logger(__name__)

_redis_client: Optional[sync_redis.Redis] = None


def get_redis() -> sync_redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = sync_redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


WORKFLOW_KEY_PREFIX = "workflow:"
WORKFLOW_TTL = 86400  # 24 hours


def save_workflow_state(state: WorkflowState) -> None:
    r = get_redis()
    key = f"{WORKFLOW_KEY_PREFIX}{state.workflow_id}"
    r.setex(key, WORKFLOW_TTL, state.model_dump_json())


def load_workflow_state(workflow_id: str) -> Optional[WorkflowState]:
    r = get_redis()
    key = f"{WORKFLOW_KEY_PREFIX}{workflow_id}"
    data = r.get(key)
    if not data:
        return None
    return WorkflowState.model_validate_json(data)


def update_workflow_status(workflow_id: str, status: WorkflowStatus, **kwargs) -> None:
    state = load_workflow_state(workflow_id)
    if state:
        state.status = status
        for k, v in kwargs.items():
            if hasattr(state, k):
                setattr(state, k, v)
        save_workflow_state(state)


@celery_app.task(
    bind=True,
    name="tasks.run_workflow",
    max_retries=1,
    default_retry_delay=30,
)
def run_workflow_task(self, workflow_id: str, business_input_dict: dict) -> dict:
    publisher = get_publisher()
    logger.info("workflow_task_started", workflow_id=workflow_id, task_id=self.request.id)

    try:
        bi = BusinessInput(**business_input_dict)

        update_workflow_status(workflow_id, WorkflowStatus.RUNNING)
        publisher.publish_workflow_status(workflow_id, "running", 5.0)

        initial_state: GraphState = {
            "workflow_id": workflow_id,
            "business_input": bi,
            "research_output": None,
            "memory_context": None,
            "strategy_output": None,
            "critic_output": None,
            "planner_output": None,
            "qa_output": None,
            "final_report": None,
            "agent_logs": [],
            "current_agent": "orchestrator",
            "critic_iterations": 0,
            "status": "running",
            "error": None,
            "total_tokens": 0,
            "total_cost_usd": 0.0,
        }

        # asyncio.run() works here because Celery uses fork-based workers with no existing event loop
        from workflows.graph import run_workflow
        final_state = asyncio.run(run_workflow(initial_state))

        existing = load_workflow_state(workflow_id)
        if existing:
            existing.status = WorkflowStatus.COMPLETED
            existing.research_output = final_state.get("research_output")
            existing.strategy_output = final_state.get("strategy_output")
            existing.critic_output = final_state.get("critic_output")
            existing.planner_output = final_state.get("planner_output")
            existing.qa_output = final_state.get("qa_output")
            existing.final_report = final_state.get("final_report")
            existing.agent_logs = final_state.get("agent_logs", [])
            existing.total_tokens = final_state.get("total_tokens", 0)
            existing.total_cost_usd = final_state.get("total_cost_usd", 0.0)
            existing.critic_iterations = final_state.get("critic_iterations", 0)
            existing.completed_at = datetime.utcnow()
            save_workflow_state(existing)

        publisher.publish_workflow_status(workflow_id, "completed", 100.0)
        publisher.publish_done(workflow_id)

        logger.info(
            "workflow_task_completed",
            workflow_id=workflow_id,
            tokens=final_state.get("total_tokens"),
            cost=final_state.get("total_cost_usd"),
        )
        return {"status": "completed", "workflow_id": workflow_id}

    except Exception as exc:
        logger.error("workflow_task_failed", workflow_id=workflow_id, error=str(exc))
        update_workflow_status(
            workflow_id,
            WorkflowStatus.FAILED,
            error=str(exc),
            completed_at=datetime.utcnow(),
        )
        publisher.publish_workflow_status(workflow_id, "failed", 0.0)
        publisher.publish_done(workflow_id)
        raise
