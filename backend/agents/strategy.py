import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, StrategyOutput
from models.state import GraphState
from prompts.strategy import STRATEGY_SYSTEM, STRATEGY_USER, STRATEGY_CRITIC_FEEDBACK_SECTION

logger = structlog.get_logger(__name__)


class StrategyAgent(BaseAgent):
    agent_name = AgentName.STRATEGY

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        iteration = state.get("critic_iterations", 0) + 1
        t0 = time.monotonic()

        if iteration > 1:
            self._publish(
                workflow_id, AgentStatus.RUNNING,
                f"Regenerating strategy (iteration {iteration}) based on critic feedback...",
                iteration=iteration,
            )
        else:
            self._publish(workflow_id, AgentStatus.RUNNING, "Generating business strategy...")

        research = state.get("research_output")
        research_summary = json.dumps(research.model_dump(), indent=2) if research else "No research data available."

        critic_feedback_section = ""
        if state.get("critic_output") and iteration > 1:
            critic = state["critic_output"]
            issues = "\n".join(f"- {f}" for f in critic.weak_reasoning_flags + critic.missing_elements)
            improvements = "\n".join(f"- {s}" for s in critic.improvement_suggestions)
            critic_feedback_section = STRATEGY_CRITIC_FEEDBACK_SECTION.format(
                score=critic.quality_score,
                issues=issues or "None specified",
                improvements=improvements or "Improve overall quality",
            )

        messages = [
            {"role": "system", "content": STRATEGY_SYSTEM},
            {"role": "user", "content": STRATEGY_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                target_audience=bi.target_audience,
                goals=bi.goals,
                constraints=bi.constraints or "None",
                research_summary=research_summary[:3000],
                memory_context=state.get("memory_context") or "No prior context.",
                critic_feedback_section=critic_feedback_section,
                iteration=iteration,
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="strategy",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="strategy")
            parsed["iteration"] = iteration
            strategy_output = StrategyOutput(**parsed)
        except Exception as e:
            logger.error("strategy_failed", workflow_id=workflow_id, error=str(e), iteration=iteration)
            self._publish(workflow_id, AgentStatus.FAILED, f"Strategy generation failed: {str(e)}")
            return {
                "current_agent": "critic",
                "agent_logs": [self._make_log(AgentStatus.FAILED, str(e), iteration=iteration)],
                "error": str(e),
            }

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Strategy generated (iteration {iteration}). "
            f"{len(strategy_output.key_recommendations)} recommendations produced.",
            tokens=tokens, model=meta.get("model"), duration_ms=duration,
            cost_usd=cost, iteration=iteration,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"Strategy iteration {iteration} complete",
            duration_ms=duration,
            tokens=tokens,
            model=meta.get("model"),
            cost_usd=cost,
            iteration=iteration,
            workflow_id=workflow_id,
        )

        return {
            "strategy_output": strategy_output,
            "current_agent": "critic",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
