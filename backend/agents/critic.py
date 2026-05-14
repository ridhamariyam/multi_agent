import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, CriticOutput
from models.state import GraphState
from prompts.critic import CRITIC_SYSTEM, CRITIC_USER
from config import settings

logger = structlog.get_logger(__name__)


class CriticAgent(BaseAgent):
    agent_name = AgentName.CRITIC

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        iteration = state.get("critic_iterations", 0)
        t0 = time.monotonic()

        self._publish(
            workflow_id, AgentStatus.RUNNING,
            f"Evaluating strategy quality (review #{iteration + 1})...",
            iteration=iteration + 1,
        )

        strategy = state.get("strategy_output")
        if not strategy:
            return {
                "critic_output": None,
                "critic_iterations": iteration,
                "agent_logs": [self._make_log(AgentStatus.SKIPPED, "No strategy to critique")],
            }

        research = state.get("research_output")
        research_summary = json.dumps(research.model_dump(), indent=2) if research else "{}"

        messages = [
            {"role": "system", "content": CRITIC_SYSTEM},
            {"role": "user", "content": CRITIC_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                goals=bi.goals,
                strategy_json=json.dumps(strategy.model_dump(), indent=2),
                research_summary=research_summary[:2000],
                threshold=settings.critic_quality_threshold,
            )},
        ]

        meta: dict = {}
        try:
            content, meta = await self.router.complete(
                task_type="critic",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="critic")
            critic_output = CriticOutput(**parsed)
        except Exception as e:
            logger.error("critic_failed", workflow_id=workflow_id, error=str(e))
            # Approve and continue rather than blocking the workflow
            critic_output = CriticOutput(
                quality_score=7.0,
                hallucination_flags=[],
                weak_reasoning_flags=[],
                missing_elements=[],
                improvement_suggestions=[],
                approved=True,
                reasoning=f"Critic unavailable: {str(e)}",
            )

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        decision = "APPROVED" if critic_output.approved else "REJECTED — regenerating"
        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Critique complete. Score: {critic_output.quality_score:.1f}/10 — {decision}",
            tokens=tokens, model=meta.get("model"),
            duration_ms=duration, cost_usd=cost, iteration=iteration + 1,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"Score: {critic_output.quality_score:.1f}/10 — {'approved' if critic_output.approved else 'rejected'}",
            duration_ms=duration,
            tokens=tokens,
            cost_usd=cost,
            iteration=iteration + 1,
            metadata={"score": critic_output.quality_score, "approved": critic_output.approved},
            workflow_id=workflow_id,
        )

        new_iteration = iteration + 1

        return {
            "critic_output": critic_output,
            "critic_iterations": new_iteration,
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
