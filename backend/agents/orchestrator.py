import time
import json
from typing import Optional
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, AgentLog
from models.state import GraphState
from prompts.orchestrator import ORCHESTRATOR_SYSTEM, ORCHESTRATOR_USER

logger = structlog.get_logger(__name__)


class OrchestratorAgent(BaseAgent):
    agent_name = AgentName.ORCHESTRATOR

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Analyzing request...")
        logger.info("orchestrator_start", workflow_id=workflow_id)

        messages = [
            {"role": "system", "content": ORCHESTRATOR_SYSTEM},
            {"role": "user", "content": ORCHESTRATOR_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                target_audience=bi.target_audience,
                goals=bi.goals,
                constraints=bi.constraints or "None specified",
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="orchestrator",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="orchestrator")
        except Exception as e:
            logger.error("orchestrator_failed", error=str(e))
            self._publish(workflow_id, AgentStatus.FAILED, f"Orchestrator failed: {str(e)}")
            return {
                "current_agent": "research",
                "agent_logs": [self._make_log(AgentStatus.FAILED, str(e))],
                "error": str(e),
            }

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Domain: {parsed.get('domain', 'unknown')}, Complexity: {parsed.get('complexity', 'medium')}",
            tokens=tokens, model=meta.get("model"), duration_ms=duration, cost_usd=cost,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"Request analyzed — type: {parsed.get('request_type')}, domain: {parsed.get('domain')}",
            duration_ms=duration,
            tokens=tokens,
            model=meta.get("model"),
            cost_usd=cost,
            metadata=parsed,
            workflow_id=workflow_id,
        )

        return {
            "current_agent": "research",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
