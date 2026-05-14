# Business Analysis Pipeline

Accepts a business problem description and runs it through a multi-agent workflow: research → strategy → critique → planning → report. Output is a structured markdown report covering market analysis, go-to-market strategy, and an execution roadmap.

---

## How it works

```
orchestrator → research → memory → strategy → critic ──→ planner → qa → report
```

| Stage | Agent | Model | What it does |
|-------|-------|-------|-------------|
| 1 | Orchestrator | gpt-4o-mini | Categorizes the request, extracts metadata |
| 2 | Research | gpt-4o-mini | Web search + competitive landscape, trends, audience |
| 3 | Memory | ChromaDB | Pulls relevant context from past runs |
| 4 | Strategy | gpt-4o | GTM strategy, pricing, growth, positioning |
| 5 | Critic | gpt-4o | Scores the strategy, flags weak reasoning, triggers regeneration |
| 6 | Planner | gpt-4o-mini | Milestones, sprint tasks, resource plan |
| 7 | QA | gpt-4o-mini | Consistency check across outputs |
| 8 | Report | gpt-4o | Final markdown report |

The critic loop runs up to `MAX_CRITIC_ITERATIONS` times (default: 3). If the score stays below threshold, the workflow proceeds rather than blocking.

---

## Stack

- FastAPI + Uvicorn, LangGraph, Celery + Redis, ChromaDB, OpenAI SDK
- DuckDuckGo search for live web retrieval in the research step
- Streamlit frontend (polling-based)
- Redis: task queue + pub/sub log streaming + per-agent trace storage
- ChromaDB: semantic search across prior workflow runs

---

## Setup

### Requirements

- Python 3.12+
- OpenRouter key
- Docker

### Docker Compose

```bash
cp backend/.env.example backend/.env
# Fill in OpenRouter_key
docker compose up --build
```

Services:
- Frontend: http://localhost:8501
- Backend API: http://localhost:8000
- API docs: http://localhost:8000/docs
- Celery Flower: http://localhost:5555
- ChromaDB: http://localhost:8001

### Local development

```bash
docker run -d -p 6379:6379 redis:7-alpine
docker run -d -p 8001:8000 chromadb/chroma:latest

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

uvicorn main:app --reload --port 8000
# separate terminal:
celery -A celery_app worker --loglevel=info

cd frontend
pip install -r requirements.txt
streamlit run app.py
```

---

## Configuration

```
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.openai.com/v1

MODEL_LARGE=gpt-4o          # strategy, critic, report
MODEL_MEDIUM=gpt-4o-mini    # research, planner, orchestrator
MODEL_SMALL=gpt-4o-mini     # qa, memory

MAX_CRITIC_ITERATIONS=3
CRITIC_QUALITY_THRESHOLD=7.0
MAX_COST_PER_WORKFLOW=2.0
```

OpenRouter:
```
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_API_KEY=sk-or-...
MODEL_LARGE=anthropic/claude-3-5-sonnet
MODEL_MEDIUM=openai/gpt-4o-mini
```

---

## Architecture notes

**Why LangGraph over a hand-rolled loop:** The critic retry requires conditional branching on graph state. `add_conditional_edges` handles this cleanly. Tradeoff: LangGraph is opinionated about state — every node receives the full `GraphState` TypedDict and returns a partial dict update.

**Why Celery over FastAPI background tasks:** Background tasks die if the server restarts mid-analysis. Celery tasks survive restarts and are visible in Flower. Tradeoff: separate worker process and broker to operate.

**`asyncio.run()` inside a sync Celery task:** LangGraph's `ainvoke` is async; Celery fork-pool workers are sync. `asyncio.run()` works because each worker process has no existing event loop. Would break with gevent/eventlet pools.

**ChromaDB HTTP vs embedded:** `chromadb_client.py` tries HTTP mode first (when `CHROMA_HOST` is set) and falls back to embedded. Embedded is fine locally; HTTP mode is required when backend and ChromaDB are in separate containers.

**DuckDuckGo for web search:** No API key, no cost. Research agent runs 3 queries with a thread pool executor (DDGS is synchronous). 8-second timeout with fallback to model knowledge if search fails or returns nothing.

**Redis for trace storage:** Span data is written to Redis sorted lists during execution. FastAPI reads them for the `/workflow/{id}/trace` endpoint. Avoids running an OTEL collector while keeping the format compatible.

---

## Security

**Prompt injection** (`security/prompt_guard.py`): ~30 patterns across instruction overrides, role hijacking, system injection, code execution, and exfiltration attempts. Blocks at the route layer, before any LLM call. Returns HTTP 400 with the flagging category.

**Rate limiting** (`security/rate_limiter.py`): Sliding window, 10 req/min per IP, Redis sorted sets. Pipeline-based for atomic check-and-record. Returns HTTP 429.

**Cost guard:** LLM router tracks cumulative cost per workflow and raises if `MAX_COST_PER_WORKFLOW` is exceeded mid-run.

Note on rate limiting in proxied deployments: `request.client.host` will be the proxy IP. Set up `X-Real-IP` forwarding or extract it from `X-Forwarded-For` if per-user limiting matters.

---

## Failure modes

**Checkpointing:** After each agent node, `_checkpoint()` in `graph.py` saves partial outputs to Redis. If a worker crashes, the last checkpoint survives. Recovery is manual — resubmit.

**Critic fallback:** LLM call failure defaults to `approved=True` with score 7.0 so the workflow continues.

**QA fallback:** Same — QA failure defaults to approved so the report still generates.

**ChromaDB unavailability:** Memory agent catches all errors and returns empty context; rest of workflow is unaffected.

**LLM retries:** Up to 4 attempts with exponential backoff on rate limit and 5xx errors. Falls back to the configured fallback model if the primary is exhausted.

---

## Observability

The **Observability** tab shows per-agent latency bars, tokens, cost, and model used. Data is stored in Redis under `trace:{workflow_id}` and served from `GET /api/v1/workflow/{id}/trace`.

Structlog writes JSON to stdout. Each log line includes `workflow_id`, `agent`, and timing. In production, route to a log aggregator and build dashboards from there.

---

## Limitations

**Research is snippet-based.** DuckDuckGo returns short snippets, not full pages. The model synthesizes from snippets plus its training data. For niche domains, model priors dominate.

**The critic is a heuristic.** A score of 7/10 means "acceptable by the model's judgment," not by any external standard.

**Memory doesn't survive redeployment.** ChromaDB data is in a Docker volume. Fresh volume = no memory. For shared team use, configure persistent HTTP-mode ChromaDB.

**Cost table drifts.** The per-model cost estimates in `services/llm_router.py` are hardcoded to late 2024 pricing.

**No mid-workflow resume.** Checkpoints survive crashes for debugging, but there's no automatic retry from the last checkpoint. Resubmit.

---

## Project structure

```
backend/
  agents/          # one file per agent
  api/routes/      # submit, status, logs (SSE + polling), trace, report
  memory/          # ChromaDB client and vector store
  models/          # Pydantic schemas, LangGraph state TypedDict
  observability/   # structlog config, Redis pub/sub publisher, trace storage
  prompts/         # system and user prompt strings
  security/        # prompt injection detection, rate limiter
  services/        # LLM router: model selection, retry, cost tracking
  tasks/           # Celery task wrapping asyncio.run(workflow)
  tools/           # web search (DuckDuckGo)
  workflows/       # LangGraph graph, per-node checkpointing

frontend/
  app.py           # Streamlit app: status, logs, observability, report tabs
```

---

## Tests

```bash
cd backend
pytest tests/ -v
```

Covers routing logic and schema validation. No network calls.
