from collections import defaultdict
from models.schemas import EvalJob, Bottleneck, FailureCluster
from engine.utils.llm import get_llm_judge
import json


OPTIMIZATION_HINTS = {
    "web_search": "Add result caching or switch to a faster search API",
    "retriever": "Check vector index health; add approximate search (HNSW)",
    "planner": "Pre-compute plan templates for common task patterns",
    "reflector": "Tighten reflection prompt to reduce ambiguity and retries",
    "executor": "Parallelize independent tool calls where possible",
    "calculator": "Cache deterministic computations",
    "default": "Profile this node and consider batching or parallelism",
}


def _get_suggestion(node_name: str) -> str:
    for key, hint in OPTIMIZATION_HINTS.items():
        if key in node_name.lower():
            return hint
    return OPTIMIZATION_HINTS["default"]


def detect_bottlenecks(job: EvalJob) -> list[Bottleneck]:
    node_stats: dict[str, dict] = defaultdict(lambda: {"total_ms": 0, "count": 0, "retries": 0})

    run_total = 0
    for traj in job.trajectories:
        for step in traj.steps:
            key = f"{step.node_name}:{step.tool_calls[0].name}" if step.tool_calls else step.node_name
            node_stats[key]["total_ms"] += step.latency_ms
            node_stats[key]["count"] += 1
            if step.error:
                node_stats[key]["retries"] += 1
        run_total += traj.total_latency_ms

    if run_total == 0:
        return []

    bottlenecks = []
    for node, stats in node_stats.items():
        pct = stats["total_ms"] / run_total
        if pct >= 0.1 or stats["retries"] > 0:
            bottlenecks.append(Bottleneck(
                node=node,
                pct_latency=round(pct, 3),
                avg_ms=round(stats["total_ms"] / stats["count"], 1),
                total_ms=round(stats["total_ms"], 1),
                call_count=stats["count"],
                retry_count=stats["retries"],
                suggestion=_get_suggestion(node),
            ))

    return sorted(bottlenecks, key=lambda b: b.pct_latency, reverse=True)[:5]


CLUSTER_LABEL_PROMPT = """These failed AI agent runs share similar errors. Write a 3-5 word label describing the root cause.

Errors:
{errors}

Return ONLY a JSON object: {{"label": "Short Root Cause Label"}}
"""


def cluster_failures(job: EvalJob) -> list[FailureCluster]:
    """Embed failure trajectories and cluster by root cause."""
    failed_trajs = [t for t in job.trajectories if t.error or any(s.error for s in t.steps)]

    if len(failed_trajs) < 2:
        return []

    try:
        from sentence_transformers import SentenceTransformer
        import hdbscan
        import numpy as np

        model = SentenceTransformer("all-MiniLM-L6-v2")

        texts = []
        for t in failed_trajs:
            error = t.error or next((s.error for s in t.steps if s.error), "unknown error")
            output = str(t.final_output)[:200] if t.final_output else ""
            texts.append(f"{error} {output}")

        embeddings = model.encode(texts)
        clusterer = hdbscan.HDBSCAN(min_cluster_size=2, metric="euclidean")
        labels = clusterer.fit_predict(embeddings)

        clusters: dict[int, list] = defaultdict(list)
        for i, label in enumerate(labels):
            clusters[int(label)].append(i)

        llm = get_llm_judge()
        result = []

        for cluster_id, indices in clusters.items():
            if cluster_id == -1:
                continue  # noise
            errors_sample = [texts[i][:200] for i in indices[:5]]
            prompt = CLUSTER_LABEL_PROMPT.format(errors="\n".join(errors_sample))

            try:
                response = llm.invoke(prompt)
                content = response.content.strip()
                if content.startswith("```"):
                    content = "\n".join(content.split("\n")[1:-1])
                parsed = json.loads(content)
                cluster_label = parsed.get("label", f"Cluster {cluster_id}")
            except Exception:
                cluster_label = f"Failure pattern {cluster_id}"

            result.append(FailureCluster(
                cluster_id=cluster_id,
                label=cluster_label,
                size=len(indices),
                run_ids=[failed_trajs[i].run_id for i in indices],
                representative_error=texts[indices[0]][:300],
            ))

        return sorted(result, key=lambda c: c.size, reverse=True)

    except ImportError:
        return []


def reporter_node(state: dict) -> dict:
    """Detects bottlenecks, clusters failures, compiles final report."""
    job: EvalJob = state["job"]

    job.bottlenecks = detect_bottlenecks(job)
    job.failure_clusters = cluster_failures(job)

    return {**state, "job": job}
