from fastapi import APIRouter, HTTPException
import structlog

from models.schemas import ReportResponse, WorkflowStatus
from tasks.workflow_tasks import load_workflow_state

router = APIRouter()
logger = structlog.get_logger(__name__)


@router.get("/report/{workflow_id}", response_model=ReportResponse)
async def get_report(workflow_id: str) -> ReportResponse:
    state = load_workflow_state(workflow_id)
    if not state:
        raise HTTPException(status_code=404, detail=f"Workflow {workflow_id} not found")

    if state.status == WorkflowStatus.RUNNING or state.status == WorkflowStatus.PENDING:
        raise HTTPException(status_code=202, detail="Workflow still in progress")

    if state.status == WorkflowStatus.FAILED:
        raise HTTPException(
            status_code=500,
            detail=f"Workflow failed: {state.error or 'Unknown error'}",
        )

    if not state.final_report:
        raise HTTPException(status_code=404, detail="Report not yet available")

    return ReportResponse(
        workflow_id=workflow_id,
        report_markdown=state.final_report,
        research_output=state.research_output,
        strategy_output=state.strategy_output,
        planner_output=state.planner_output,
        qa_output=state.qa_output,
        total_tokens=state.total_tokens,
        total_cost_usd=state.total_cost_usd,
        completed_at=state.completed_at,
    )
