from fastapi import APIRouter, HTTPException, Request
from datetime import datetime
import ulid
import structlog

from models.schemas import (AnalysisRequest, AnalysisResponse, WorkflowStatus, WorkflowState)
from tasks.workflow_tasks import run_workflow_task, save_workflow_state
from security import prompt_guard, rate_limiter

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.post("/analyze", response_model=AnalysisResponse, status_code=202)
async def submit_analysis(request: AnalysisRequest, http_request: Request) -> AnalysisResponse:
    client_ip = http_request.client.host if http_request.client else "unknown"

    # Rate limit: 10 requests per minute per IP
    if not rate_limiter.is_allowed(client_ip):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Try again in a minute.")

    # Prompt injection check across all user-supplied fields
    bi = request.business_input
    flagged = prompt_guard.check_all_fields({
        "company_description": bi.company_description,
        "product_details": bi.product_details,
        "target_audience": bi.target_audience,
        "goals": bi.goals,
        "constraints": bi.constraints or "",
    })
    if flagged:
        field, pattern, category = flagged
        logger.warning("prompt_injection_detected", field=field, category=category, client_ip=client_ip)
        raise HTTPException(status_code=400, detail=f"Input rejected: disallowed content in '{field}'.")

    workflow_id = str(ulid.ULID())

    initial_state = WorkflowState(
        workflow_id=workflow_id,
        status=WorkflowStatus.PENDING,
        business_input=request.business_input,
    )
    save_workflow_state(initial_state)

    run_workflow_task.apply_async(
        args=[workflow_id, request.business_input.model_dump()],
        task_id=workflow_id,
        priority={"high": 9, "normal": 5, "low": 1}.get(request.priority, 5),
    )

    logger.info("analysis_submitted", workflow_id=workflow_id, priority=request.priority, client_ip=client_ip)

    return AnalysisResponse(
        workflow_id=workflow_id,
        status=WorkflowStatus.PENDING,
        message="Analysis submitted. Use workflow_id to track progress.",
        estimated_duration_seconds=120,
    )
