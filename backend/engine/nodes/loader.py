import importlib.util
import sys
import os
from pathlib import Path
from models.schemas import EvalJob, TestCase


def load_node(state: dict) -> dict:
    """
    Loads a LangGraph agent from a file path.
    Validates it has a `graph` attribute (compiled LangGraph).
    Returns agent module + tool names extracted from the graph.
    """
    job: EvalJob = state["job"]
    agent_path = job.agent_path

    # Resolve path - check /agents dir first, then absolute
    candidates = [
        Path(f"/agents/{agent_path}"),
        Path(agent_path),
        Path(f"/agents/{agent_path}.py"),
    ]
    resolved = None
    for c in candidates:
        if c.exists():
            resolved = c
            break

    if resolved is None:
        raise FileNotFoundError(f"Agent not found: {agent_path}. Tried: {[str(c) for c in candidates]}")

    # Load module dynamically
    spec = importlib.util.spec_from_file_location("agent_module", resolved)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(resolved.parent))
    spec.loader.exec_module(module)

    # Validate it's a compiled LangGraph
    if not hasattr(module, "graph"):
        raise AttributeError(
            f"Agent module must expose a `graph` variable (compiled LangGraph). "
            f"Found attributes: {[a for a in dir(module) if not a.startswith('_')]}"
        )

    graph = module.graph

    # Extract tool names if the module exposes them
    tool_names = []
    if hasattr(module, "tools"):
        tool_names = [t.name if hasattr(t, "name") else str(t) for t in module.tools]
    elif hasattr(module, "TOOLS"):
        tool_names = [t.name if hasattr(t, "name") else str(t) for t in module.TOOLS]

    # Extract agent description for test case generation
    agent_description = getattr(module, "DESCRIPTION", f"LangGraph agent at {agent_path}")
    agent_system_prompt = getattr(module, "SYSTEM_PROMPT", "")

    return {
        **state,
        "agent_module": module,
        "agent_graph": graph,
        "agent_tool_names": tool_names,
        "agent_description": agent_description,
        "agent_system_prompt": agent_system_prompt,
    }
