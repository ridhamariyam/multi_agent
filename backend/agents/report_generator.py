import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus
from models.state import GraphState
from memory.vector_store import store_workflow_artifacts
from prompts.report import REPORT_SYSTEM, REPORT_USER

logger = structlog.get_logger(__name__)


class ReportGeneratorAgent(BaseAgent):
    agent_name = AgentName.REPORT

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Generating executive strategic report...")

        research = state.get("research_output")
        strategy = state.get("strategy_output")
        planner = state.get("planner_output")
        qa = state.get("qa_output")

        messages = [
            {"role": "system", "content": REPORT_SYSTEM},
            {"role": "user", "content": REPORT_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                target_audience=bi.target_audience,
                goals=bi.goals,
                constraints=bi.constraints or "None",
                research_json=json.dumps(research.model_dump(), indent=2)[:2000] if research else "{}",
                strategy_json=json.dumps(strategy.model_dump(), indent=2)[:2500] if strategy else "{}",
                planner_json=json.dumps(planner.model_dump(), indent=2)[:2000] if planner else "{}",
                qa_json=json.dumps(qa.model_dump(), indent=2) if qa else "{}",
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="report",
                messages=messages,
                workflow_id=workflow_id,
            )
            final_report = content
        except Exception as e:
            logger.error("report_failed", workflow_id=workflow_id, error=str(e))
            self._publish(workflow_id, AgentStatus.FAILED, f"Report generation failed: {str(e)}")
            return {
                "final_report": f"# Report Generation Failed\n\n{str(e)}",
                "agent_logs": [self._make_log(AgentStatus.FAILED, str(e))],
                "error": str(e),
            }

        # Persist key artifacts to memory for future recall
        try:
            await store_workflow_artifacts(workflow_id, dict(state))
        except Exception as e:
            logger.warning("memory_persist_failed", workflow_id=workflow_id, error=str(e))

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Report generated — {len(final_report)} characters",
            tokens=tokens, model=meta.get("model"), duration_ms=duration, cost_usd=cost,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            "Executive report generated successfully",
            duration_ms=duration, tokens=tokens, model=meta.get("model"), cost_usd=cost,
            workflow_id=workflow_id,
        )

        return {
            "final_report": final_report,
            "status": "completed",
            "current_agent": "done",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
