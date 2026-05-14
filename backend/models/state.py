from typing import TypedDict, Optional, Annotated
import operator
from .schemas import (
    BusinessInput, ResearchOutput, StrategyOutput, CriticOutput,
    PlannerOutput, QAOutput, AgentLog, WorkflowStatus, AgentName
)


def merge_logs(existing: list[AgentLog], new: list[AgentLog]) -> list[AgentLog]:
    return existing + new


class GraphState(TypedDict):
    workflow_id: str
    business_input: BusinessInput

    research_output: Optional[ResearchOutput]
    memory_context: Optional[str]
    strategy_output: Optional[StrategyOutput]
    critic_output: Optional[CriticOutput]
    planner_output: Optional[PlannerOutput]
    qa_output: Optional[QAOutput]
    final_report: Optional[str]

    # Annotated reducer — LangGraph merges lists across node returns rather than replacing
    agent_logs: Annotated[list[AgentLog], merge_logs]

    current_agent: str
    critic_iterations: int
    status: str
    error: Optional[str]
    total_tokens: int
    total_cost_usd: float
