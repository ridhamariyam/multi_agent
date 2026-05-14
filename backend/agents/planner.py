import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, PlannerOutput
from models.state import GraphState
from prompts.planner import PLANNER_SYSTEM, PLANNER_USER

logger = structlog.get_logger(__name__)


class PlannerAgent(BaseAgent):
    agent_name = AgentName.PLANNER

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Building execution roadmap and sprint plan...")

        strategy = state.get("strategy_output")
        if not strategy:
            return {
                "planner_output": None,
                "current_agent": "qa",
                "agent_logs": [self._make_log(AgentStatus.SKIPPED, "No strategy available for planning")],
            }

        messages = [
            {"role": "system", "content": PLANNER_SYSTEM},
            {"role": "user", "content": PLANNER_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                goals=bi.goals,
                constraints=bi.constraints or "None",
                strategy_json=json.dumps(strategy.model_dump(), indent=2)[:3000],
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="planner",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="planner")
            planner_output = PlannerOutput(**parsed)
        except Exception as e:
            logger.error("planner_failed", workflow_id=workflow_id, error=str(e))
            self._publish(workflow_id, AgentStatus.FAILED, f"Planner failed: {str(e)}")
            return {
                "planner_output": None,
                "current_agent": "qa",
                "agent_logs": [self._make_log(AgentStatus.FAILED, str(e))],
                "error": str(e),
            }

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Execution plan ready — {len(planner_output.milestones)} milestones, "
            f"{len(planner_output.sprint_tasks)} tasks, {planner_output.total_duration_weeks} weeks",
            tokens=tokens, model=meta.get("model"), duration_ms=duration, cost_usd=cost,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"{len(planner_output.milestones)} milestones, {len(planner_output.sprint_tasks)} sprint tasks",
            duration_ms=duration, tokens=tokens, model=meta.get("model"), cost_usd=cost,
            workflow_id=workflow_id,
        )

        return {
            "planner_output": planner_output,
            "current_agent": "qa",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
