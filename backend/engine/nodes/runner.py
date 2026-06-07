import time
import uuid
import logging
from datetime import datetime
from typing import Any
from models.schemas import (
    EvalJob, Trajectory, TrajectoryStep, ToolCall,
    StepStatus, WSMessage
)
from engine.utils.otel import trace_node

logger = logging.getLogger(__name__)
# engine/nodes/runner.py (add at top)
import importlib.util
import sys
import os
from sqlalchemy.ext.asyncio import AsyncSession
from db.database import async_session_maker
from db.models import AgentRepo

def load_agent_from_repo(repo_path: str, entry_point: str):
    """Dynamically import a module from a repo folder and return its `graph`."""
    if repo_path not in sys.path:
        sys.path.insert(0, repo_path)

    module_name = entry_point.replace('/', '.').replace('.py', '')
    entry_full = os.path.join(repo_path, entry_point)
    if not os.path.exists(entry_full):
        raise FileNotFoundError(f"Entry point {entry_point} not found in repo")

    spec = importlib.util.spec_from_file_location(module_name, entry_full)
    if spec is None:
        raise ImportError(f"Could not load module from {entry_full}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)

    if not hasattr(module, "graph"):
        raise AttributeError(f"Module {module_name} does not define 'graph'")
    return module.graph

class TrajectoryCapture:
    def __init__(self, graph, job_id: str, run_id: str, broadcast_fn=None):
        self.graph = graph
        self.job_id = job_id
        self.run_id = run_id
        self.broadcast_fn = broadcast_fn
        self.steps: list[TrajectoryStep] = []
        # Track seen tool call IDs across the entire trajectory to avoid duplicates
        self._seen_tool_call_ids = set()

    def run(self, input_message: str) -> tuple[Any, list[TrajectoryStep]]:
        step_index = 0
        prev_snapshot = {}
        final_output = None
        agent_node_name = getattr(self.graph, "agent_node_name", "agent")
        config = {"run_name": f"eval-{self.run_id[:8]}"}
        last_full_state = None
        
        logger.info(f"🚀 Starting trajectory capture for run {self.run_id}")
        logger.info(f"   Agent node name: {agent_node_name}")

        try:
            for chunk in self.graph.stream(
                {"messages": [{"role": "user", "content": input_message}]},
                config=config,
                stream_mode="updates",
            ):
                # Normalize chunk to a {node_name: node_output} dict
                if isinstance(chunk, dict) and "messages" in chunk and len(chunk) == 1:
                    current_messages = chunk["messages"]
                    prev_msgs = prev_snapshot.get("messages", [])
                    node_name = self._infer_node_name(prev_msgs, current_messages)
                    node_output = {"messages": current_messages}
                    last_full_state = node_output
                    logger.info(f"🔍 State update detected, inferred node: {node_name}")
                elif isinstance(chunk, dict):
                    normalized = {}
                    for k, v in chunk.items():
                        if isinstance(v, list):
                            normalized[k] = {"messages": v}
                        else:
                            normalized[k] = v
                    if normalized:
                        node_name, node_output = next(iter(normalized.items()))
                        last_full_state = node_output
                        logger.info(f"🔍 Node update detected: {node_name}")
                    else:
                        continue
                else:
                    logger.warning(f"⚠️ Unexpected chunk type: {type(chunk)}")
                    continue

                start_ms = time.time() * 1000
                logger.info(f"📝 Processing step {step_index}: {node_name}")

                with trace_node(node_name, self.job_id, self.run_id, step_index) as (span, trace_id, span_id):
                    # Extract only new tool calls (deduplicated)
                    tool_calls = self._extract_tool_calls(node_output, node_name)
                    latency_ms = time.time() * 1000 - start_ms
                    tokens = self._count_tokens(node_output)

                    logger.info(f"   ⏱️ Latency: {latency_ms:.2f}ms")
                    logger.info(f"   🔧 New tool calls found: {len(tool_calls)}")
                    if tool_calls:
                        for tc in tool_calls:
                            logger.info(f"      - {tc.name}: {str(tc.args)[:100]}")

                    current_snapshot = self._serialize_state(node_output)
                    diff = self._compute_diff(prev_snapshot, current_snapshot)

                    step = TrajectoryStep(
                        step_index=step_index,
                        node_name=node_name,
                        status=StepStatus.COMPLETE,
                        latency_ms=latency_ms,
                        tokens_used=tokens,
                        cost_usd=self._estimate_cost(tokens),
                        tool_calls=tool_calls,
                        state_snapshot=current_snapshot,
                        state_diff=diff,
                        otel_trace_id=trace_id,
                        otel_span_id=span_id,
                    )

                    span.set_attribute("latency_ms", latency_ms)
                    span.set_attribute("tokens", tokens)
                    span.set_attribute("tool_calls", len(tool_calls))

                    self.steps.append(step)
                    prev_snapshot = current_snapshot
                    step_index += 1

                    if node_name == agent_node_name:
                        final_output = node_output
                        logger.info(f"   🤖 Final output captured from agent node")

                    if self.broadcast_fn:
                        self.broadcast_fn(WSMessage(
                            type="step_complete",
                            job_id=self.job_id,
                            data={"run_id": self.run_id, "step": step.model_dump(mode="json")},
                        ))

            if final_output is None and last_full_state:
                final_output = last_full_state
                logger.warning(f"⚠️ Using last_full_state as final output")

            logger.info(f"✅ Trajectory capture completed with {len(self.steps)} steps")

        except Exception as e:
            logger.error(f"❌ Error in trajectory capture: {str(e)}", exc_info=True)
            error_step = TrajectoryStep(
                step_index=step_index,
                node_name="error",
                status=StepStatus.ERROR,
                latency_ms=0,
                error=str(e),
            )
            self.steps.append(error_step)
            raise

        return final_output, self.steps

    def _infer_node_name(self, prev_messages: list, curr_messages: list) -> str:
        if len(curr_messages) > len(prev_messages):
            last_msg = curr_messages[-1]
            msg_type = getattr(last_msg, "type", None) or (last_msg.get("type") if isinstance(last_msg, dict) else None)
            logger.debug(f"   Inferring node from message type: {msg_type}")
            if msg_type == "tool":
                return "tools"
            else:
                return "agent"
        return "unknown"

    def _extract_tool_calls(self, node_output: Any, node_name: str) -> list[ToolCall]:
        """
        Extract unique tool calls from an agent node.
        Only considers the latest AI message and uses tool_call_id for deduplication.
        """
        # Only process agent nodes (tool calls are generated by the agent, not by tools)
        if node_name != "agent":
            return []

        if not isinstance(node_output, dict):
            return []

        messages = node_output.get("messages", [])
        if not messages:
            return []

        # Get the latest message only
        latest_msg = messages[-1]
        msg_type = getattr(latest_msg, "type", None) or (latest_msg.get("type") if isinstance(latest_msg, dict) else None)

        # Only AI messages can have tool calls
        if msg_type not in ("ai", "AIMessage"):
            return []

        raw_tcs = getattr(latest_msg, "tool_calls", None)
        if not raw_tcs and isinstance(latest_msg, dict):
            raw_tcs = latest_msg.get("tool_calls")

        if not raw_tcs:
            return []

        # Build a map of tool_call_id -> result from all tool messages in this state
        tool_results = {}
        for msg in messages:
            t = getattr(msg, "type", None) or (msg.get("type") if isinstance(msg, dict) else None)
            if t == "tool":
                tid = getattr(msg, "tool_call_id", None) or (msg.get("tool_call_id") if isinstance(msg, dict) else None)
                content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else None)
                if tid:
                    tool_results[tid] = content

        new_calls = []
        for tc in raw_tcs:
            tc_id = tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", None)
            # Skip if we've already seen this tool call in a previous step
            if tc_id and tc_id in self._seen_tool_call_ids:
                logger.debug(f"      Skipping duplicate tool call {tc_id}")
                continue

            name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", "")
            args = tc.get("args") if isinstance(tc, dict) else getattr(tc, "args", {})

            new_calls.append(ToolCall(
                name=name or "",
                args=args or {},
                result=tool_results.get(tc_id),
            ))

            if tc_id:
                self._seen_tool_call_ids.add(tc_id)

        return new_calls

    def _extract_final_text(self, node_output: Any) -> str:
        if not isinstance(node_output, dict):
            return str(node_output)[:2000]  # increased from 800
        messages = node_output.get("messages", [])
        for msg in reversed(messages):
            content = getattr(msg, "content", None) or (msg.get("content") if isinstance(msg, dict) else None)
            if content and isinstance(content, str) and content.strip():
                return content[:2000]  # increased from 800
        return str(node_output)[:1000]  # increased from 400

    def _serialize_state(self, node_output: Any) -> dict:
        if not isinstance(node_output, dict):
            return {"output": str(node_output)[:500]}
        result = {}
        for k, v in node_output.items():
            if k == "messages":
                result[k] = [self._serialize_message(m) for m in v[-3:]]
            elif isinstance(v, (str, int, float, bool, list, dict, type(None))):
                result[k] = v
            else:
                result[k] = str(v)[:200]
        return result

    def _serialize_message(self, msg) -> dict:
        if isinstance(msg, dict):
            return {k: str(v)[:300] for k, v in msg.items()}
        return {
            "type": getattr(msg, "type", type(msg).__name__),
            "content": str(getattr(msg, "content", ""))[:300],
        }

    def _compute_diff(self, prev: dict, curr: dict) -> dict:
        diff = {}
        for k in set(prev) | set(curr):
            if prev.get(k) != curr.get(k):
                diff[k] = {"before": prev.get(k), "after": curr.get(k)}
        return diff

    def _count_tokens(self, node_output: Any) -> int:
        if not isinstance(node_output, dict):
            return 0
        messages = node_output.get("messages", [])
        total = 0
        for msg in messages:
            content = getattr(msg, "content", "") if not isinstance(msg, dict) else msg.get("content", "")
            total += len(str(content).split()) * 1.3
        return int(total)

    def _estimate_cost(self, tokens: int) -> float:
        return (tokens / 1_000_000) * 0.075


def runner_node(state: dict) -> dict:
    job: EvalJob = state["job"]
    broadcast_fn = state.get("broadcast_fn")
    agent_path = job.agent_path
    graph = None

    # Resolve graph
    if agent_path.startswith("REPO:"):
        parts = agent_path.split(":", 2)
        if len(parts) != 3:
            raise ValueError(f"Invalid REPO marker: {agent_path}")
        _, repo_id, entry_point = parts

        # Fetch repo info from DB (synchronous)
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        import os
        db_url = os.getenv("DATABASE_URL", "").replace("postgresql+asyncpg://", "postgresql://")
        sync_engine = create_engine(db_url)
        SyncSession = sessionmaker(sync_engine)
        with SyncSession() as session:
            repo = session.query(AgentRepo).filter(AgentRepo.id == repo_id).first()
            if not repo:
                raise FileNotFoundError(f"Agent repo {repo_id} not found or expired")
            repo_path = repo.extract_path
            if not os.path.isdir(repo_path):
                raise FileNotFoundError(f"Repo directory missing: {repo_path}")
        graph = load_agent_from_repo(repo_path, entry_point)
    else:
        # Legacy module loader (adjust to your existing logic)
        graph = state["agent_graph"]   # or load from module path

    # 2. Run trajectories (same as before)
    trajectories = []
    total_latency = 0
    logger.info(f"🏃 Starting runner_node for job {job.id} with {len(job.test_cases)} test cases")

    for idx, tc in enumerate(job.test_cases):
        run_id = str(uuid.uuid4())
        start = time.time()
        capture = TrajectoryCapture(graph, job.id, run_id, broadcast_fn)

        logger.info(f"📋 Processing test case {idx+1}/{len(job.test_cases)}: {tc.id}")
        logger.info(f"   Input: {tc.input[:100]}...")

        try:
            final_output, steps = capture.run(tc.input)
            total_ms = (time.time() - start) * 1000
            final_text = capture._extract_final_text(final_output) if final_output else None

            all_tool_calls = [tc_call.name for step in steps for tc_call in step.tool_calls]
            logger.info(f"   ✅ Trajectory completed in {total_ms:.2f}ms")
            logger.info(f"   📊 Steps: {len(steps)}, Tool calls: {len(all_tool_calls)}")
            logger.info(f"   🔧 Tools used: {list(dict.fromkeys(all_tool_calls))}")
            logger.info(f"   📝 Final output: {final_text[:100] if final_text else 'None'}...")

            traj = Trajectory(
                run_id=run_id,
                job_id=job.id,
                test_case_id=tc.id,
                agent_path=job.agent_path,
                steps=steps,
                final_output=final_text,
                total_latency_ms=total_ms,
                total_tokens=sum(s.tokens_used for s in steps),
                total_cost_usd=sum(s.cost_usd for s in steps),
                completed_at=datetime.utcnow(),
            )
        except Exception as e:
            total_ms = (time.time() - start) * 1000
            logger.error(f"   ❌ Trajectory failed: {str(e)}", exc_info=True)
            traj = Trajectory(
                run_id=run_id,
                job_id=job.id,
                test_case_id=tc.id,
                agent_path=job.agent_path,
                steps=capture.steps,
                total_latency_ms=total_ms,
                completed_at=datetime.utcnow(),
                error=str(e),
            )

        trajectories.append(traj)
        total_latency += traj.total_latency_ms

    job.trajectories = trajectories
    job.avg_latency_ms = total_latency / len(trajectories) if trajectories else 0
    

    logger.info(f"🏁 Runner_node completed. Avg latency: {job.avg_latency_ms:.2f}ms")
    return {**state, "job": job}