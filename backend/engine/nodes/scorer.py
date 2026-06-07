import json
from models.schemas import EvalJob, EvalScore, Trajectory, TestCase
from engine.utils.llm import get_llm_judge

JUDGE_PROMPT = """You are an expert evaluator for AI agent systems. Be fair but rigorous.

INPUT: {input}
EXPECTED TOOLS: {expected_tools}
EXPECTED OUTPUT KEYWORDS: {expected_output_contains}
ACTUAL TOOLS USED: {actual_tools}
AGENT FINAL ANSWER: {final_output}
STEPS: {n_steps} | ERRORS: {had_errors}

Score 0.0-1.0. A passing answer correctly addresses the input using appropriate tools.
Return ONLY this JSON, no extra text:
{{"score": 0.0, "reasoning": "one sentence", "tool_accuracy": 0.0, "completeness": 0.0}}"""


def _score_trajectory(traj: Trajectory, tc: TestCase, llm) -> EvalScore:
    actual_tools = [tc_call.name for step in traj.steps for tc_call in step.tool_calls]
    had_errors = traj.error is not None or any(s.error for s in traj.steps)

    # Truncate final output aggressively to avoid 400s from token limits
    final_out = str(traj.final_output)[:400] if traj.final_output else "None (no output produced)"

    prompt = JUDGE_PROMPT.format(
        input=tc.input[:300],
        expected_tools=tc.expected_tools,
        expected_output_contains=tc.expected_output_contains,
        final_output=final_out,
        actual_tools=actual_tools,
        n_steps=len(traj.steps),
        had_errors=had_errors,
    )

    try:
        response = llm.invoke(prompt)
        content = response.content if hasattr(response, "content") else str(response)
        content = content.strip()
        # Strip markdown fences
        if content.startswith("```"):
            lines = content.split("\n")
            content = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])
        parsed = json.loads(content)
    except Exception as e:
        # Don't silently zero — use heuristics only
        parsed = {"score": None, "reasoning": f"Judge error: {e}", "tool_accuracy": 0.0, "completeness": 0.0}

    tool_accuracy = _score_tool_calls(actual_tools, tc.expected_tools)
    output_score = _score_output(traj.final_output, tc.expected_output_contains)

    llm_score = parsed.get("score")
    if llm_score is None:
        # Judge failed — fall back to pure heuristics
        overall = tool_accuracy * 0.5 + output_score * 0.5
    else:
        llm_score = float(llm_score)
        overall = llm_score * 0.5 + tool_accuracy * 0.3 + output_score * 0.2

    # Penalty for hard errors (not retries)
    if traj.error:
        overall *= 0.4

    return EvalScore(
        run_id=traj.run_id,
        test_case_id=traj.test_case_id,
        llm_judge_score=float(llm_score) if llm_score is not None else 0.0,
        llm_judge_reasoning=parsed.get("reasoning", ""),
        tool_call_accuracy=tool_accuracy,
        trajectory_completeness=float(parsed.get("completeness", 0.0)),
        overall_score=round(overall, 3),
        passed=overall >= 0.6,
    )


def _score_tool_calls(actual: list[str], expected: list[str]) -> float:
    if not expected:
        return 1.0  # no tool requirement = full marks
    hits = sum(1 for e in expected if e in actual)
    return hits / len(expected)


def _score_output(output: str | None, expected_contains: list[str]) -> float:
    if not expected_contains:
        return 1.0 if output else 0.3
    if not output:
        return 0.0
    output_lower = output.lower()
    hits = sum(1 for kw in expected_contains if kw.lower() in output_lower)
    return hits / len(expected_contains)


def scorer_node(state: dict) -> dict:
    job: EvalJob = state["job"]
    llm = get_llm_judge()
    tc_map = {tc.id: tc for tc in job.test_cases}
    scores = []

    for traj in job.trajectories:
        tc = tc_map.get(traj.test_case_id)
        if tc is None:
            continue
        score = _score_trajectory(traj, tc, llm)
        scores.append(score)

    job.scores = scores
    job.pass_rate = sum(1 for s in scores if s.passed) / len(scores) if scores else 0.0
    return {**state, "job": job}
