import time
import json
import re
from typing import Optional, Any
from datetime import datetime
import structlog

from services.llm_router import LLMRouter, create_router
from observability.logger import get_publisher
from observability.tracing import record_span
from models.schemas import AgentLog, AgentName, AgentStatus

logger = structlog.get_logger(__name__)


class BaseAgent:
    agent_name: AgentName = None

    def __init__(self, router: Optional[LLMRouter] = None):
        self.router = router or create_router()
        self.publisher = get_publisher()

    def _publish(self, workflow_id: str, status: AgentStatus, message: str, **kw) -> None:
        self.publisher.publish(
            workflow_id=workflow_id,
            agent=self.agent_name.value,
            status=status.value,
            message=message,
            **kw,
        )

    def _make_log(
        self,
        status: AgentStatus,
        message: str,
        duration_ms: Optional[int] = None,
        tokens: Optional[int] = None,
        model: Optional[str] = None,
        cost_usd: Optional[float] = None,
        iteration: Optional[int] = None,
        metadata: Optional[dict] = None,
        workflow_id: Optional[str] = None,
    ) -> AgentLog:
        if workflow_id and duration_ms is not None and status in (AgentStatus.COMPLETED, AgentStatus.FAILED):
            end_ms = int(time.time() * 1000)
            start_ms = end_ms - duration_ms
            record_span(
                workflow_id=workflow_id,
                agent=self.agent_name.value,
                start_ms=start_ms,
                end_ms=end_ms,
                status=status.value,
                tokens=tokens or 0,
                cost_usd=cost_usd or 0.0,
                model=model,
                iteration=iteration,
            )
        return AgentLog(
            agent=self.agent_name,
            status=status,
            message=message,
            timestamp=datetime.utcnow(),
            duration_ms=duration_ms,
            tokens_used=tokens,
            model_used=model,
            cost_usd=cost_usd,
            iteration=iteration,
            metadata=metadata or {},
        )

    def _parse_json(self, content: str, context: str = "") -> dict:
        text = content.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            logger.error("json_parse_failed", context=context, preview=text[:200])
            raise ValueError(f"JSON parse failed in {self.agent_name}")

