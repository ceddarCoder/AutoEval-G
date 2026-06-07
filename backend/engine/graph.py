from langgraph.graph import StateGraph, END
from engine.nodes.loader import load_node
from engine.nodes.planner import plan_node
from engine.nodes.runner import runner_node
from engine.nodes.scorer import scorer_node
from engine.nodes.reporter import reporter_node
from models.schemas import EvalJob, JobStatus
from typing import Any


def build_eval_graph():
    """Builds the LangGraph eval pipeline: LOAD → PLAN → RUN → SCORE → REPORT"""

    graph = StateGraph(dict)

    graph.add_node("load", load_node)
    graph.add_node("plan", plan_node)
    graph.add_node("run", runner_node)
    graph.add_node("score", scorer_node)
    graph.add_node("report", reporter_node)

    graph.set_entry_point("load")
    graph.add_edge("load", "plan")
    graph.add_edge("plan", "run")
    graph.add_edge("run", "score")
    graph.add_edge("score", "report")
    graph.add_edge("report", END)

    return graph.compile()


eval_graph = build_eval_graph()


def run_eval(job: EvalJob, broadcast_fn=None) -> EvalJob:
    """
    Execute the full eval pipeline for a job.
    broadcast_fn: optional callable(WSMessage) for real-time updates.
    """
    initial_state = {
        "job": job,
        "broadcast_fn": broadcast_fn,
    }

    try:
        final_state = eval_graph.invoke(initial_state)
        result_job: EvalJob = final_state["job"]
        result_job.status = JobStatus.COMPLETE
    except Exception as e:
        job.status = JobStatus.FAILED
        job.error = str(e)
        return job

    return result_job
