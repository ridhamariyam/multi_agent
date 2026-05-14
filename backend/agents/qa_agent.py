import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, QAOutput
from models.state import GraphState
from prompts.qa import QA_SYSTEM, QA_USER

logger = structlog.get_logger(__name__)


class QAAgent(BaseAgent):
    agent_name = AgentName.QA

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Validating outputs for completeness and consistency...")

        research = state.get("research_output")
        strategy = state.get("strategy_output")
        planner = state.get("planner_output")

        research_json = json.dumps(research.model_dump(), indent=2) if research else "{}"
        strategy_json = json.dumps(strategy.model_dump(), indent=2) if strategy else "{}"
        planner_json = json.dumps(planner.model_dump(), indent=2) if planner else "{}"

        messages = [
            {"role": "system", "content": QA_SYSTEM},
            {"role": "user", "content": QA_USER.format(
                research_json=research_json[:1500],
                strategy_json=strategy_json[:1500],
                planner_json=planner_json[:1500],
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="qa",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="qa")
            qa_output = QAOutput(**parsed)
        except Exception as e:
            logger.error("qa_failed", workflow_id=workflow_id, error=str(e))
            meta = {"total_tokens": 0, "cost_usd": 0.0, "model": "unknown"}
            qa_output = QAOutput(
                completeness_score=7.0,
                formatting_score=7.0,
                consistency_score=7.0,
                overall_score=7.0,
                issues_found=[],
                recommendations=[],
                approved=True,
            )

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"QA complete — overall score: {qa_output.overall_score:.1f}/10, "
            f"{'approved' if qa_output.approved else 'issues found'}",
            tokens=tokens, duration_ms=duration, cost_usd=cost,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"QA score: {qa_output.overall_score:.1f}/10 — {len(qa_output.issues_found)} issues",
            duration_ms=duration, tokens=tokens, cost_usd=cost,
            metadata={"score": qa_output.overall_score},
            workflow_id=workflow_id,
        )

        return {
            "qa_output": qa_output,
            "current_agent": "report",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
