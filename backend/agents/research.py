import time
import json
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus, ResearchOutput
from models.state import GraphState
from prompts.research import RESEARCH_SYSTEM, RESEARCH_USER
from tools.web_search import multi_search, format_for_prompt

logger = structlog.get_logger(__name__)


class ResearchAgent(BaseAgent):
    agent_name = AgentName.RESEARCH

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Conducting market and competitive research...")

        # Derive focus areas from any prior orchestrator metadata in logs
        focus_areas = "Market landscape, competitors, target audience, growth opportunities"
        for log in state.get("agent_logs", []):
            if log.agent == AgentName.ORCHESTRATOR and log.metadata.get("focus_areas"):
                focus_areas = ", ".join(log.metadata["focus_areas"])
                break

        # Live web search: generate queries and fetch current data
        self._publish(workflow_id, AgentStatus.RUNNING, "Running web searches for current market data...")
        search_queries = [
            f"{bi.company_description[:80]} market competitors",
            f"{bi.product_details[:80]} market trends 2024",
            f"{bi.target_audience[:60]} industry analysis",
        ]
        try:
            web_results = await multi_search(search_queries, max_results=4)
            web_context = format_for_prompt(web_results)
            logger.info("web_search_complete", workflow_id=workflow_id, results=len(web_results))
        except Exception as e:
            logger.warning("web_search_error", workflow_id=workflow_id, error=str(e))
            web_context = "Web search unavailable."
            web_results = []

        messages = [
            {"role": "system", "content": RESEARCH_SYSTEM},
            {"role": "user", "content": RESEARCH_USER.format(
                company_description=bi.company_description,
                product_details=bi.product_details,
                target_audience=bi.target_audience,
                goals=bi.goals,
                constraints=bi.constraints or "None",
                memory_context=state.get("memory_context") or "No prior context available.",
                focus_areas=focus_areas,
                web_context=web_context,
            )},
        ]

        try:
            content, meta = await self.router.complete(
                task_type="research",
                messages=messages,
                response_format={"type": "json_object"},
                workflow_id=workflow_id,
            )
            parsed = self._parse_json(content, context="research")
            # Inject web sources into data_sources if present
            if web_results:
                existing = parsed.get("data_sources", [])
                web_urls = [r["url"] for r in web_results if r.get("url")][:3]
                parsed["data_sources"] = list(dict.fromkeys(existing + web_urls))
            research_output = ResearchOutput(**parsed)
        except Exception as e:
            logger.error("research_failed", workflow_id=workflow_id, error=str(e))
            self._publish(workflow_id, AgentStatus.FAILED, f"Research failed: {str(e)}")
            return {
                "current_agent": "strategy",
                "agent_logs": [self._make_log(AgentStatus.FAILED, str(e))],
                "error": str(e),
            }

        duration = int((time.monotonic() - t0) * 1000)
        tokens = meta.get("total_tokens", 0)
        cost = meta.get("cost_usd", 0.0)

        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            f"Research complete. Found {len(research_output.competitor_analysis)} competitors, "
            f"{len(research_output.market_trends)} trends ({len(web_results)} web sources), "
            f"confidence: {research_output.confidence_score}/10",
            tokens=tokens, model=meta.get("model"), duration_ms=duration, cost_usd=cost,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            f"Market research complete — {len(research_output.competitor_analysis)} competitors analyzed",
            duration_ms=duration,
            tokens=tokens,
            model=meta.get("model"),
            cost_usd=cost,
            workflow_id=workflow_id,
        )

        return {
            "research_output": research_output,
            "current_agent": "memory",
            "agent_logs": [log],
            "total_tokens": state.get("total_tokens", 0) + tokens,
            "total_cost_usd": state.get("total_cost_usd", 0.0) + cost,
        }
