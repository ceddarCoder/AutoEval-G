import json
import os
from models.schemas import EvalJob, TestCase
from engine.utils.llm import get_llm_judge


PLANNER_PROMPT = """You are an expert at generating test cases for AI agents.

Agent description: {description}
Agent tools: {tools}
System prompt: {system_prompt}

Generate {n} diverse test cases that thoroughly evaluate this agent.
Cover: happy paths, edge cases, multi-step reasoning, tool chaining, ambiguous inputs.

Return ONLY valid JSON, no markdown, no explanation:
{{
  "test_cases": [
    {{
      "id": "tc_1",
      "input": "user message here",
      "expected_tools": ["tool_name"],
      "expected_output_contains": ["keyword1", "keyword2"],
      "metadata": {{"difficulty": "easy|medium|hard", "category": "category_name"}}
    }}
  ]
}}
"""


def plan_node(state: dict) -> dict:
    """Generates test cases using LLM based on agent capabilities."""
    job: EvalJob = state["job"]
    tool_names = state.get("agent_tool_names", [])
    description = state.get("agent_description", "AI agent")
    system_prompt = state.get("agent_system_prompt", "")
    n = job.n_runs

    prompt = PLANNER_PROMPT.format(
        description=description,
        tools=", ".join(tool_names) if tool_names else "unknown",
        system_prompt=system_prompt[:500] if system_prompt else "not provided",
        n=n,
    )

    llm = get_llm_judge()
    response = llm.invoke(prompt)
    content = response.content if hasattr(response, "content") else str(response)

    # Strip markdown fences if present
    content = content.strip()
    if content.startswith("```"):
        lines = content.split("\n")
        content = "\n".join(lines[1:-1]) if lines[-1].strip() == "```" else "\n".join(lines[1:])

    parsed = json.loads(content)
    test_cases = [TestCase(**tc) for tc in parsed["test_cases"]]

    # Update job with test cases
    job.test_cases = test_cases
    return {**state, "job": job}
