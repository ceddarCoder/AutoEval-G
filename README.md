# AutoEval-G

> Trajectory-aware observability and evaluation infrastructure for autonomous AI systems.

Most people evaluate agents by final output. AutoEval-G evaluates by **execution intelligence** — capturing full state trajectories, clustering failure patterns, and detecting latency bottlenecks automatically.

## Quick start

```bash
git clone <your-repo>
cd autoevalg

# 1. Add API keys
cp .env.example .env
# Edit .env — add GEMINI_API_KEY (free at https://ai.google.dev)

# 2. Start everything
docker-compose up

# 3. Open the dashboard
open http://localhost:3000

# 4. Jaeger traces
open http://localhost:16686
```

## What it does

**Trajectory replay** — drag a timeline scrubber to any step, see the full agent state, tool calls with args/results, state diff between steps, and OTEL trace IDs linking to Jaeger.

**Bottleneck detection** — automatically identifies which nodes consume the most latency and suggests optimizations (e.g. "executor:web_search → 43% of total latency → add result caching").

**Failure clustering** — embeds failed trajectories with `sentence-transformers`, groups by `HDBSCAN`, labels each cluster with an LLM. 23 failures → 3 root causes.

**Regression diffing** — select two jobs, compare step-by-step. Green = improved, red = degraded.

**LLM-as-judge scoring** — Gemini Flash Lite with Groq fallback. Scores on tool accuracy, output quality, trajectory completeness.

## Evaluating your own agent

Your agent file must export a `graph` variable (compiled LangGraph):

```python
# my_agent.py
from langgraph.graph import StateGraph
# ...
graph = builder.compile()  # <-- required

DESCRIPTION = "What this agent does"  # optional but improves test generation
tools = [tool1, tool2]               # optional, used for test case planning
```

Then submit via the dashboard or API:

```bash
curl -X POST http://localhost:8000/jobs \
  -H "x-api-key: dev-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"agent_path": "my_agent.py", "n_runs": 10}'
```

## Architecture

```
Next.js dashboard
      ↕ REST + WebSocket
FastAPI (port 8000)
    ↙           ↘
Celery+Redis   PostgreSQL
      ↓
Eval engine (LangGraph)
  LOAD → PLAN → RUN → SCORE → REPORT
      ↓               ↓
  Jaeger OTEL    Gemini/Groq judge
```

## Stack

FastAPI · LangGraph · Celery · Redis · PostgreSQL · OpenTelemetry · Jaeger · sentence-transformers · HDBSCAN · Next.js 14 · Recharts ·
