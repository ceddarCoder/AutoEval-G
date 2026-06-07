# AutoEval-G 🔍

> **Trajectory-aware observability and evaluation infrastructure for autonomous AI systems.**

[![Python](https://img.shields.io/badge/Python-3.11-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111-green.svg)](https://fastapi.tiangolo.com)
[![LangGraph](https://img.shields.io/badge/LangGraph-0.1.5-orange.svg)](https://python.langchain.com/docs/langgraph)
[![Next.js](https://img.shields.io/badge/Next.js-14-black.svg)](https://nextjs.org)

Most platforms evaluate AI agents by their final output. **AutoEval-G evaluates by execution intelligence.** 

AutoEval-G intercepts your LangGraph agent's execution, capturing full state trajectories, clustering failure patterns using unsupervised ML, and detecting latency bottlenecks automatically. It essentially acts as an MRI for your multi-agent system.

---

## ✨ Hero Features

- **🎬 Trajectory Replay:** A timeline scrubber that lets you drag to any execution step to see the exact state at that moment, complete with GitHub-style inline state diffs.
- **🧬 Unsupervised Failure Clustering:** Automatically embeds failed trajectories using `sentence-transformers` and groups them via `HDBSCAN`. 100 failed runs are instantly clustered into 3 actionable root causes, labeled by an LLM.
- **⏱️ Bottleneck Detection:** Automatically flags which graph nodes consume the highest percentage of total latency and suggests actionable optimizations.
- **🔬 OpenTelemetry Native:** Every node execution is wrapped in an OTEL span. Click any step in the UI to jump directly into the embedded Jaeger trace.
- **⚖️ LLM-as-Judge Scoring:** Evaluates runs using Gemini 3.1 Flash Lite (with Groq fallback) based on trajectory completeness, tool call accuracy, and output quality.

---

## 🏗️ Architecture

AutoEval-G is built as a fully decoupled, asynchronous distributed system to handle massive concurrent evaluations without blocking the API.

```mermaid
graph TD
    UI[Next.js Frontend] <-->|REST & WebSockets| API[FastAPI Backend]
    API -->|Writes Metadata| DB[(PostgreSQL)]
    API -->|Dispatches Jobs| Redis[Redis Broker]
    Redis --> Worker[Celery Worker]
    Worker <-->|Executes Agent| EvalGraph[LangGraph Eval Engine]
    Worker -->|Streams Traces| Jaeger[Jaeger UI / OpenTelemetry]
    Worker -->|Publishes Live Steps| Redis
    Redis -->|WebSocket Stream| API
```

---

## 🚀 Quick Start

Ensure you have Docker and Docker Compose installed.

### 1. Clone & Configure
```bash
git clone https://github.com/yourusername/autoevalg.git
cd autoevalg

# Set up environment variables
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY (Free at https://ai.google.dev)
```

### 2. Launch Infrastructure
```bash
docker-compose up -d
```
This single command spins up PostgreSQL, Redis, Jaeger, the FastAPI backend, the Celery worker, and the Next.js frontend.

### 3. Open the Dashboards
- **Main Dashboard:** `http://localhost:3000`
- **Jaeger Traces:** `http://localhost:16686`
- **API Docs:** `http://localhost:8000/docs`

---

## 🛠️ Evaluating Your Own Agent

AutoEval-G can evaluate **any** compiled LangGraph agent. 

Simply ensure your agent file exports a compiled graph variable named `graph`:

```python
# agents/my_custom_agent.py
from langgraph.graph import StateGraph

# ... define nodes and edges ...

graph = builder.compile()  # <-- AutoEval-G looks for this variable
```

Submit a job via the Dashboard UI, or trigger it programmatically via the API:

```bash
curl -X POST http://localhost:8000/jobs \
  -H "x-api-key: dev-secret-key" \
  -H "Content-Type: application/json" \
  -d '{"agent_path": "agents/my_custom_agent.py", "n_runs": 10}'
```

---

## 💻 Tech Stack

- **Orchestration:** LangGraph
- **Backend:** FastAPI, Python 3.11
- **Async Queue:** Celery + Redis
- **Database:** PostgreSQL (with SQLAlchemy/asyncpg)
- **Observability:** OpenTelemetry + Jaeger
- **Machine Learning:** `sentence-transformers`, `HDBSCAN`, `scikit-learn`
- **LLMs:** `langchain-google-genai` (Gemini Flash Lite), `langchain-groq` (Llama-3.3-70b)
- **Frontend:** Next.js 14, TailwindCSS, Recharts
- **Deployment:** Docker Compose

---
*Built to bring surgical observability to multi-agent AI systems.*
