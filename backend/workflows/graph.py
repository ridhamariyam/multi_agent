# Topology:
#   orchestrator → research → memory → strategy → critic
#                                          ↑            ↓ (score < threshold)
#                                     (regenerate) ←────┘
#                                          ↓ (approved)
#                                       planner → qa → report → END
from langgraph.graph import StateGraph, END
import structlog

from models.state import GraphState
from agents import (
    OrchestratorAgent, ResearchAgent, MemoryAgent,
    StrategyAgent, CriticAgent, PlannerAgent, QAAgent, ReportGeneratorAgent,
)
from services.llm_router import LLMRouter
from config import settings

logger = structlog.get_logger(__name__)


def _checkpoint(node_name: str, result: dict, workflow_id: str) -> None:
    # Save partial outputs to Redis so the state is inspectable if the worker dies.
    try:
        from tasks.workflow_tasks import load_workflow_state, save_workflow_state
        from models.schemas import AgentName
        wf = load_workflow_state(workflow_id)
        if wf:
            try:
                wf.current_agent = AgentName(node_name)
            except ValueError:
                pass
            for field in ("research_output", "strategy_output", "critic_output",
                          "planner_output", "qa_output", "final_report"):
                if field in result and result[field] is not None:
                    setattr(wf, field, result[field])
            save_workflow_state(wf)
    except Exception as e:
        logger.warning("checkpoint_failed", node=node_name, workflow_id=workflow_id, error=str(e))


def build_graph(router: LLMRouter) -> StateGraph:
    # One router instance shared across all agents so token/cost totals are accurate.
    orchestrator = OrchestratorAgent(router=router)
    research = ResearchAgent(router=router)
    memory = MemoryAgent(router=router)
    strategy = StrategyAgent(router=router)
    critic = CriticAgent(router=router)
    planner = PlannerAgent(router=router)
    qa = QAAgent(router=router)
    reporter = ReportGeneratorAgent(router=router)

    async def orchestrator_node(state: GraphState) -> dict:
        result = await orchestrator.run(state)
        _checkpoint("orchestrator", result, state["workflow_id"])
        return result

    async def research_node(state: GraphState) -> dict:
        result = await research.run(state)
        _checkpoint("research", result, state["workflow_id"])
        return result

    async def memory_node(state: GraphState) -> dict:
        result = await memory.run(state)
        _checkpoint("memory", result, state["workflow_id"])
        return result

    async def strategy_node(state: GraphState) -> dict:
        result = await strategy.run(state)
        _checkpoint("strategy", result, state["workflow_id"])
        return result

    async def critic_node(state: GraphState) -> dict:
        result = await critic.run(state)
        _checkpoint("critic", result, state["workflow_id"])
        return result

    async def planner_node(state: GraphState) -> dict:
        result = await planner.run(state)
        _checkpoint("planner", result, state["workflow_id"])
        return result

    async def qa_node(state: GraphState) -> dict:
        result = await qa.run(state)
        _checkpoint("qa", result, state["workflow_id"])
        return result

    async def report_node(state: GraphState) -> dict:
        result = await reporter.run(state)
        _checkpoint("report", result, state["workflow_id"])
        return result

    def should_regenerate(state: GraphState) -> str:
        critic_output = state.get("critic_output")
        iterations = state.get("critic_iterations", 0)

        if critic_output is None:
            logger.warning("critic_output_missing_proceeding", workflow_id=state.get("workflow_id"))
            return "continue"

        if not critic_output.approved and iterations < settings.max_critic_iterations:
            logger.info(
                "critic_rejected_regenerating",
                score=critic_output.quality_score,
                iteration=iterations,
                workflow_id=state.get("workflow_id"),
            )
            return "regenerate"

        if iterations >= settings.max_critic_iterations:
            logger.warning(
                "max_critic_iterations_reached",
                iterations=iterations,
                score=critic_output.quality_score,
                workflow_id=state.get("workflow_id"),
            )

        return "continue"

    workflow = StateGraph(GraphState)

    workflow.add_node("orchestrator", orchestrator_node)
    workflow.add_node("research", research_node)
    workflow.add_node("memory", memory_node)
    workflow.add_node("strategy", strategy_node)
    workflow.add_node("critic", critic_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("qa", qa_node)
    workflow.add_node("report", report_node)

    workflow.set_entry_point("orchestrator")
    workflow.add_edge("orchestrator", "research")
    workflow.add_edge("research", "memory")
    workflow.add_edge("memory", "strategy")
    workflow.add_edge("strategy", "critic")
    workflow.add_conditional_edges("critic", should_regenerate, {"regenerate": "strategy", "continue": "planner"})
    workflow.add_edge("planner", "qa")
    workflow.add_edge("qa", "report")
    workflow.add_edge("report", END)

    return workflow.compile()


async def run_workflow(initial_state: GraphState) -> GraphState:
    from services.llm_router import create_router
    router = create_router()
    graph = build_graph(router)

    logger.info("workflow_starting", workflow_id=initial_state["workflow_id"])
    final_state = await graph.ainvoke(initial_state)
    logger.info(
        "workflow_complete",
        workflow_id=initial_state["workflow_id"],
        total_tokens=final_state.get("total_tokens"),
        total_cost=final_state.get("total_cost_usd"),
        critic_iterations=final_state.get("critic_iterations"),
    )
    return final_state
