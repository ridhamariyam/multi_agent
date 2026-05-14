from fastapi import APIRouter, HTTPException
from typing import Optional
import structlog

from models.schemas import (
    WorkflowStatusResponse, WorkflowStatus, AgentName, AgentStatus
)
from tasks.workflow_tasks import load_workflow_state
from observability.tracing import get_trace

router = APIRouter()
logger = structlog.get_logger(__name__)

# Progress percentage per agent (cumulative)
_AGENT_PROGRESS: dict[str, float] = {
    "orchestrator": 10.0,
    "research": 25.0,
    "memory": 35.0,
    "strategy": 55.0,
    "critic": 65.0,
    "planner": 80.0,
    "qa": 90.0,
    "report": 100.0,
}


def _compute_agent_statuses(state) -> dict[str, AgentStatus]:
    """Derive per-agent statuses from the log history."""
    statuses: dict[str, AgentStatus] = {a.value: AgentStatus.WAITING for a in AgentName}

    for log in (state.agent_logs or []):
        agent_key = log.agent.value
        if log.status in (AgentStatus.RUNNING, AgentStatus.COMPLETED, AgentStatus.FAILED, AgentStatus.SKIPPED):
            statuses[agent_key] = log.status

    # Current agent is running
    if state.current_agent and state.current_agent in statuses:
        if statuses[state.current_agent] == AgentStatus.WAITING:
            statuses[state.current_agent] = AgentStatus.RUNNING

    return statuses


@router.get("/workflow/{workflow_id}/trace")
async def get_workflow_trace(workflow_id: str) -> list[dict]:
    """Return per-agent span data for a workflow (latency, tokens, cost per agent)."""
    state = load_workflow_state(workflow_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")
    return get_trace(workflow_id)


@router.get("/workflow/{workflow_id}", response_model=WorkflowStatusResponse)
async def get_workflow_status(workflow_id: str) -> WorkflowStatusResponse:
    state = load_workflow_state(workflow_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")

    current = state.current_agent.value if state.current_agent else None
    progress = _AGENT_PROGRESS.get(current, 0.0) if current else (
        100.0 if state.status == WorkflowStatus.COMPLETED else 0.0
    )

    return WorkflowStatusResponse(
        workflow_id=workflow_id,
        status=state.status,
        current_agent=state.current_agent,
        progress_pct=progress,
        agent_statuses=_compute_agent_statuses(state),
        total_tokens=state.total_tokens,
        total_cost_usd=state.total_cost_usd,
        started_at=state.started_at,
        completed_at=state.completed_at,
        error=state.error,
        critic_iterations=state.critic_iterations,
    )
