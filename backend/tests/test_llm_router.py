"""Tests for LLM routing logic — no network calls required."""
import pytest
from services.llm_router import route_model, estimate_cost, ROUTING_TABLE


def test_route_model_returns_correct_model_for_strategy():
    config = route_model("strategy")
    assert "gpt-4" in config.model
    assert config.temperature > 0.5
    assert config.max_tokens >= 2048


def test_route_model_returns_small_for_qa():
    config = route_model("qa")
    assert config.temperature <= 0.3


def test_route_model_fallback_for_unknown():
    config = route_model("nonexistent_task_type_xyz")
    assert config.model is not None


def test_all_tasks_have_routing():
    required = ["strategy", "critic", "research", "planner", "qa", "report", "orchestrator", "memory"]
    for task in required:
        config = route_model(task)
        assert config.model, f"No model for task: {task}"


def test_cost_estimation():
    cost = estimate_cost("gpt-4o", input_tokens=1000, output_tokens=500)
    assert cost > 0
    assert cost < 0.02  # sanity check


def test_cheaper_tasks_have_cheaper_models():
    qa_config = route_model("qa")
    strategy_config = route_model("strategy")
    qa_cost = estimate_cost(qa_config.model, 1000, 500)
    strategy_cost = estimate_cost(strategy_config.model, 1000, 500)
    assert qa_cost <= strategy_cost
