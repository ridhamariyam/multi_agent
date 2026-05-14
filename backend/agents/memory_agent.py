import time
import structlog

from .base import BaseAgent
from models.schemas import AgentName, AgentStatus
from models.state import GraphState
from memory.vector_store import retrieve_memory

logger = structlog.get_logger(__name__)


class MemoryAgent(BaseAgent):
    agent_name = AgentName.MEMORY

    async def run(self, state: GraphState) -> dict:
        workflow_id = state["workflow_id"]
        bi = state["business_input"]
        t0 = time.monotonic()

        self._publish(workflow_id, AgentStatus.RUNNING, "Querying vector memory for prior context...")

        query = f"{bi.company_description} {bi.product_details} {bi.target_audience} {bi.goals}"

        try:
            context = await retrieve_memory(query=query, workflow_id=workflow_id)
        except Exception as e:
            logger.warning("memory_retrieval_failed", workflow_id=workflow_id, error=str(e))
            context = "Memory retrieval unavailable."

        duration = int((time.monotonic() - t0) * 1000)
        self._publish(
            workflow_id, AgentStatus.COMPLETED,
            "Memory retrieval complete.",
            duration_ms=duration,
        )

        log = self._make_log(
            AgentStatus.COMPLETED,
            "Prior context retrieved from vector store.",
            duration_ms=duration,
        )

        return {
            "memory_context": context,
            "current_agent": "strategy",
            "agent_logs": [log],
        }
