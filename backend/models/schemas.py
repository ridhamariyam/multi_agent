from pydantic import BaseModel, Field, field_validator
from typing import Optional, Any
from enum import Enum
from datetime import datetime
import re


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentName(str, Enum):
    ORCHESTRATOR = "orchestrator"
    RESEARCH = "research"
    MEMORY = "memory"
    STRATEGY = "strategy"
    CRITIC = "critic"
    PLANNER = "planner"
    QA = "qa"
    REPORT = "report"


class AgentStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    WAITING = "waiting"


class BusinessInput(BaseModel):
    company_description: str = Field(..., min_length=10, max_length=2000)
    product_details: str = Field(..., min_length=10, max_length=2000)
    target_audience: str = Field(..., min_length=5, max_length=1000)
    goals: str = Field(..., min_length=10, max_length=1000)
    constraints: Optional[str] = Field(None, max_length=1000)

    @field_validator("company_description", "product_details", "goals", "target_audience")
    @classmethod
    def sanitize_input(cls, v: str) -> str:
        # Strip potential prompt injection patterns
        dangerous = [
            r"ignore previous instructions",
            r"ignore all instructions",
            r"system prompt",
            r"jailbreak",
            r"<\|.*?\|>",
            r"\[INST\]",
            r"###\s*instruction",
        ]
        lower = v.lower()
        for pattern in dangerous:
            if re.search(pattern, lower, re.IGNORECASE):
                raise ValueError("Input contains disallowed content.")
        return v.strip()


class AnalysisRequest(BaseModel):
    business_input: BusinessInput
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")


class ResearchOutput(BaseModel):
    market_overview: str
    competitor_analysis: list[dict[str, str]]
    market_trends: list[str]
    target_audience_insights: str
    key_opportunities: list[str]
    key_threats: list[str]
    data_sources: list[str]
    confidence_score: float = Field(ge=0.0, le=10.0)


class StrategyOutput(BaseModel):
    gtm_strategy: str
    pricing_strategy: str
    growth_strategy: str
    positioning: str
    key_recommendations: list[str]
    success_metrics: list[str]
    risk_mitigation: list[str]
    timeline_overview: str
    iteration: int = Field(default=1, ge=1)

    @field_validator("gtm_strategy", "pricing_strategy", "growth_strategy", "positioning", "timeline_overview", mode="before")
    @classmethod
    def coerce_to_str(cls, v: Any) -> str:
        if isinstance(v, dict):
            import json
            return json.dumps(v)
        return v


class CriticOutput(BaseModel):
    quality_score: float = Field(ge=0.0, le=10.0)
    hallucination_flags: list[str]
    weak_reasoning_flags: list[str]
    missing_elements: list[str]
    improvement_suggestions: list[str]
    approved: bool
    reasoning: str


class Milestone(BaseModel):
    title: str
    description: str
    week: int
    deliverables: list[str]
    owner_role: str


class SprintTask(BaseModel):
    title: str
    description: str
    priority: str
    estimated_hours: int
    sprint_number: int
    dependencies: list[str]


class PlannerOutput(BaseModel):
    executive_summary: str
    milestones: list[Milestone]
    sprint_tasks: list[SprintTask]
    resource_requirements: list[str]
    success_criteria: list[str]
    total_duration_weeks: int


class QAOutput(BaseModel):
    completeness_score: float = Field(ge=0.0, le=10.0)
    formatting_score: float = Field(ge=0.0, le=10.0)
    consistency_score: float = Field(ge=0.0, le=10.0)
    overall_score: float = Field(ge=0.0, le=10.0)
    issues_found: list[str]
    recommendations: list[str]
    approved: bool


class AgentLog(BaseModel):
    model_config = {"protected_namespaces": ()}

    agent: AgentName
    status: AgentStatus
    message: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    duration_ms: Optional[int] = None
    tokens_used: Optional[int] = None
    model_used: Optional[str] = None
    cost_usd: Optional[float] = None
    iteration: Optional[int] = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class WorkflowState(BaseModel):
    workflow_id: str
    status: WorkflowStatus = WorkflowStatus.PENDING
    business_input: BusinessInput
    research_output: Optional[ResearchOutput] = None
    strategy_output: Optional[StrategyOutput] = None
    critic_output: Optional[CriticOutput] = None
    planner_output: Optional[PlannerOutput] = None
    qa_output: Optional[QAOutput] = None
    final_report: Optional[str] = None
    agent_logs: list[AgentLog] = Field(default_factory=list)
    current_agent: Optional[AgentName] = None
    critic_iterations: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None
    memory_context: Optional[str] = None


class AnalysisResponse(BaseModel):
    workflow_id: str
    status: WorkflowStatus
    message: str
    estimated_duration_seconds: int = 120


class WorkflowStatusResponse(BaseModel):
    workflow_id: str
    status: WorkflowStatus
    current_agent: Optional[AgentName]
    progress_pct: float
    agent_statuses: dict[str, AgentStatus]
    total_tokens: int
    total_cost_usd: float
    started_at: datetime
    completed_at: Optional[datetime]
    error: Optional[str]
    critic_iterations: int


class LogEntry(BaseModel):
    timestamp: datetime
    agent: AgentName
    status: AgentStatus
    message: str
    tokens_used: Optional[int]
    model_used: Optional[str]
    duration_ms: Optional[int]
    cost_usd: Optional[float]


class ReportResponse(BaseModel):
    workflow_id: str
    report_markdown: str
    research_output: Optional[ResearchOutput]
    strategy_output: Optional[StrategyOutput]
    planner_output: Optional[PlannerOutput]
    qa_output: Optional[QAOutput]
    total_tokens: int
    total_cost_usd: float
    completed_at: Optional[datetime]
