from dataclasses import dataclass
from typing import Optional
import time
import structlog
from openai import AsyncOpenAI, APIError, RateLimitError
import asyncio

from config import settings

logger = structlog.get_logger(__name__)

# Approximate token costs per 1K tokens (USD, late 2024)
_COST_TABLE: dict[str, dict[str, float]] = {
    "gpt-4o": {"input": 0.0025, "output": 0.010},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4-turbo": {"input": 0.010, "output": 0.030},
}


@dataclass
class ModelConfig:
    model: str
    max_tokens: int
    temperature: float
    fallback: Optional[str] = None


ROUTING_TABLE: dict[str, ModelConfig] = {
    "strategy": ModelConfig(
        model=settings.model_large,
        max_tokens=settings.max_output_tokens_large,
        temperature=0.7,
        fallback=settings.model_medium,
    ),
    "critic": ModelConfig(
        model=settings.model_large,
        max_tokens=settings.max_output_tokens_medium,
        temperature=0.3,
        fallback=settings.model_medium,
    ),
    "report": ModelConfig(
        model=settings.model_large,
        max_tokens=settings.max_output_tokens_large,
        temperature=0.6,
        fallback=settings.model_medium,
    ),
    "research": ModelConfig(
        model=settings.model_medium,
        max_tokens=settings.max_output_tokens_medium,
        temperature=0.5,
        fallback=settings.model_small,
    ),
    "planner": ModelConfig(
        model=settings.model_medium,
        max_tokens=settings.max_output_tokens_medium,
        temperature=0.5,
        fallback=settings.model_small,
    ),
    "qa": ModelConfig(
        model=settings.model_small,
        max_tokens=settings.max_output_tokens_small,
        temperature=0.2,
    ),
    "summarization": ModelConfig(
        model=settings.model_small,
        max_tokens=settings.max_output_tokens_small,
        temperature=0.3,
    ),
    "extraction": ModelConfig(
        model=settings.model_small,
        max_tokens=settings.max_output_tokens_small,
        temperature=0.1,
    ),
    "orchestrator": ModelConfig(
        model=settings.model_medium,
        max_tokens=512,
        temperature=0.3,
    ),
    "memory": ModelConfig(
        model=settings.model_small,
        max_tokens=512,
        temperature=0.2,
    ),
}


def route_model(task_type: str) -> ModelConfig:
    config = ROUTING_TABLE.get(task_type)
    if config is None:
        logger.warning("unknown_task_type_using_medium", task_type=task_type)
        return ModelConfig(
            model=settings.model_medium,
            max_tokens=settings.max_output_tokens_medium,
            temperature=0.5,
        )
    return config


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    costs = _COST_TABLE.get(model, {"input": 0.001, "output": 0.002})
    return (input_tokens / 1000 * costs["input"]) + (output_tokens / 1000 * costs["output"])


class LLMRouter:
    def __init__(self):
        self._client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self._total_cost: float = 0.0
        self._total_tokens: int = 0

    @property
    def total_cost(self) -> float:
        return self._total_cost

    @property
    def total_tokens(self) -> int:
        return self._total_tokens

    async def complete(
        self,
        task_type: str,
        messages: list[dict],
        response_format: Optional[dict] = None,
        workflow_id: Optional[str] = None,
        override_model: Optional[str] = None,
    ) -> tuple[str, dict]:
        config = route_model(task_type)
        model = override_model or config.model

        metadata = {
            "task_type": task_type,
            "model": model,
            "workflow_id": workflow_id,
        }

        start = time.monotonic()
        try:
            content, usage = await self._call_with_retry(
                model=model,
                messages=messages,
                max_tokens=config.max_tokens,
                temperature=config.temperature,
                response_format=response_format,
            )
        except Exception as primary_err:
            if config.fallback:
                logger.warning(
                    "primary_model_failed_falling_back",
                    model=model,
                    fallback=config.fallback,
                    error=str(primary_err),
                )
                content, usage = await self._call_with_retry(
                    model=config.fallback,
                    messages=messages,
                    max_tokens=config.max_tokens,
                    temperature=config.temperature,
                    response_format=response_format,
                )
                metadata["model"] = config.fallback
                metadata["fallback_used"] = True
            else:
                raise

        elapsed_ms = int((time.monotonic() - start) * 1000)
        input_tok = usage.prompt_tokens
        output_tok = usage.completion_tokens
        cost = estimate_cost(metadata["model"], input_tok, output_tok)

        self._total_cost += cost
        self._total_tokens += input_tok + output_tok

        if self._total_cost > settings.max_cost_per_workflow:
            raise RuntimeError(
                f"Workflow cost ${self._total_cost:.4f} exceeded limit "
                f"${settings.max_cost_per_workflow:.2f}"
            )

        metadata.update({
            "input_tokens": input_tok,
            "output_tokens": output_tok,
            "total_tokens": input_tok + output_tok,
            "cost_usd": cost,
            "latency_ms": elapsed_ms,
        })

        logger.info(
            "llm_call_completed",
            task=task_type,
            model=metadata["model"],
            tokens=input_tok + output_tok,
            cost=f"${cost:.5f}",
            latency_ms=elapsed_ms,
            workflow_id=workflow_id,
        )
        return content, metadata

    async def _call_with_retry(
        self,
        model: str,
        messages: list[dict],
        max_tokens: int,
        temperature: float,
        response_format: Optional[dict] = None,
    ) -> tuple[str, object]:
        for attempt in range(1, 5):
            try:
                kwargs: dict = dict(
                    model=model,
                    messages=messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                if response_format:
                    kwargs["response_format"] = response_format

                resp = await self._client.chat.completions.create(**kwargs)
                return resp.choices[0].message.content, resp.usage

            except RateLimitError:
                wait = 2 ** attempt
                logger.warning("rate_limited", model=model, attempt=attempt, wait_s=wait)
                await asyncio.sleep(wait)
                if attempt == 4:
                    raise
            except APIError as e:
                if e.status_code and e.status_code >= 500:
                    await asyncio.sleep(2 ** attempt)
                    if attempt == 4:
                        raise
                else:
                    raise

        raise RuntimeError("Exhausted retries")


def create_router() -> LLMRouter:
    return LLMRouter()
