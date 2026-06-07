from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Any
from pydantic import BaseModel, Field
import uuid


class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"


class StepStatus(str, Enum):
    RUNNING = "running"
    COMPLETE = "complete"
    ERROR = "error"


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any]
    result: Any = None
    latency_ms: float = 0


class TrajectoryStep(BaseModel):
    step_index: int
    node_name: str
    status: StepStatus
    latency_ms: float
    tokens_used: int = 0
    cost_usd: float = 0.0
    tool_calls: list[ToolCall] = Field(default_factory=list)
    state_snapshot: dict[str, Any] = Field(default_factory=dict)
    state_diff: dict[str, Any] = Field(default_factory=dict)
    otel_trace_id: str = ""
    otel_span_id: str = ""
    error: str | None = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class Trajectory(BaseModel):
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    job_id: str
    test_case_id: str
    agent_path: str
    steps: list[TrajectoryStep] = Field(default_factory=list)
    final_output: Any = None
    total_latency_ms: float = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    started_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    error: str | None = None


class EvalScore(BaseModel):
    run_id: str
    test_case_id: str
    llm_judge_score: float = 0.0
    llm_judge_reasoning: str = ""
    tool_call_accuracy: float = 0.0
    trajectory_completeness: float = 0.0
    ragas_faithfulness: float | None = None
    ragas_answer_relevancy: float | None = None
    overall_score: float = 0.0
    passed: bool = False


class Bottleneck(BaseModel):
    node: str
    pct_latency: float
    avg_ms: float
    total_ms: float
    call_count: int
    retry_count: int = 0
    suggestion: str


class FailureCluster(BaseModel):
    cluster_id: int
    label: str
    size: int
    run_ids: list[str]
    representative_error: str


class TestCase(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    input: str
    expected_tools: list[str] = Field(default_factory=list)
    expected_output_contains: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class EvalJob(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    agent_path: str
    n_runs: int = 5
    status: JobStatus = JobStatus.PENDING
    test_cases: list[TestCase] = Field(default_factory=list)
    trajectories: list[Trajectory] = Field(default_factory=list)
    scores: list[EvalScore] = Field(default_factory=list)
    bottlenecks: list[Bottleneck] = Field(default_factory=list)
    failure_clusters: list[FailureCluster] = Field(default_factory=list)
    pass_rate: float = 0.0
    avg_latency_ms: float = 0.0
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: datetime | None = None
    error: str | None = None


class JobSubmitRequest(BaseModel):
    agent_path: str | None = None
    agent_repo_id: str | None = None
    entry_point: str = "agent.py"
    n_runs: int = Field(default=5, ge=1, le=50)


class WSMessage(BaseModel):
    type: str
    job_id: str
    data: dict[str, Any] = Field(default_factory=dict)
