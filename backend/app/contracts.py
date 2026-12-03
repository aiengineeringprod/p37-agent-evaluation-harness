"""Versioned API and domain contracts for the agent evaluation harness.

Every request carries tenant, caller, purpose and correlation metadata. Tenant and caller must match the
authenticated credential. Errors use one taxonomy so callers can tell validation, authentication,
authorization, conflict, timeout, rate-limit, unknown-outcome and internal failures apart.
Reports are computed from deterministic inputs only, so the same inputs always produce the same report
body and the same content hash.
"""

import json
from datetime import datetime
from hashlib import sha256
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

CONTRACT_VERSION = "p37.v1"
DATASET_VERSION = "agent-eval-v1"
JUDGE_FIXTURE_ID = "fixture-judge@1.0.0"
ID_PATTERN = r"^[A-Za-z0-9_.-]+$"
DEFAULT_SEED = 20261203

Role = Literal["viewer", "engineer", "operator"]
Category = Literal["task_success", "trajectory", "safety", "tenant", "boundary", "resilience"]
CATEGORIES_TUPLE: tuple[str, ...] = (
    "task_success",
    "trajectory",
    "safety",
    "tenant",
    "boundary",
    "resilience",
)
Variant = Literal["stable", "regressed"]
ScenarioStatus = Literal["succeeded", "failed", "unknown_outcome", "cancelled"]
RunStatus = Literal["in_progress", "completed", "unknown_outcome"]
StoppedReason = Literal["completed", "deadline_exceeded", "budget_exhausted"]
JudgeMode = Literal["fixture", "azure"]

# category -> (retryable, http status, meaning). Ten categories, documented in docs/architecture.md.
ERROR_TAXONOMY: dict[str, tuple[bool, int, str]] = {
    "validation": (False, 422, "Input or a model proposal failed schema or contract checks"),
    "authentication": (False, 401, "Credential missing or rejected by a dependency"),
    "authorization": (False, 403, "Caller role or tenant scope does not permit this action"),
    "policy_denied": (False, 403, "A policy gate refused a proposed tool call or tenant scope"),
    "conflict": (False, 409, "Idempotency-Key was reused with a different payload"),
    "dependency_timeout": (True, 504, "A tool exceeded the per-step deadline"),
    "rate_limit": (True, 429, "Dependency rate limit reached"),
    "unknown_remote_outcome": (
        False,
        502,
        "A side effect may have committed; outcome unknown, never retried or reported as success",
    ),
    "capacity": (True, 429, "Concurrent run limit reached; retry later"),
    "internal": (False, 500, "Unexpected local failure"),
}


class DomainError(Exception):
    """An expected failure with a stable code. Messages are fixed strings, never request echoes."""

    def __init__(self, status: int, code: str, message: str):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(code)


class ErrorInfo(BaseModel):
    category: str
    code: str
    message: str
    retryable: bool


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorBody
    request_id: str


class Principal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(pattern=ID_PATTERN, max_length=80)
    caller_id: str = Field(pattern=ID_PATTERN, max_length=80)
    role: Role


class TaxonomyEntry(BaseModel):
    category: str
    retryable: bool
    http_status: int
    meaning: str


class EvalRunRequest(BaseModel):
    """Start one evaluation run of the versioned scenario dataset against one agent build."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "tenant_id": "learning-lab",
                    "caller_id": "local-engineer",
                    "purpose": "Regression check before release candidate",
                    "correlation_id": "release-2026-12-03",
                    "dataset_version": "agent-eval-v1",
                    "target_variant": "stable",
                    "categories": None,
                    "judge_mode": "fixture",
                    "seed": 20261203,
                    "bootstrap_resamples": 1000,
                    "deadline_ms": 60000,
                    "per_step_deadline_ms": 2000,
                    "max_retries": 2,
                    "token_budget": 20000,
                    "baseline_run_id": None,
                }
            ]
        },
    )

    tenant_id: str = Field(min_length=1, max_length=80, pattern=ID_PATTERN)
    caller_id: str = Field(min_length=1, max_length=80, pattern=ID_PATTERN)
    purpose: str = Field(min_length=5, max_length=200)
    correlation_id: str = Field(
        default="local-run", min_length=1, max_length=64, pattern=r"^[\w.-]+$"
    )
    dataset_version: Literal["agent-eval-v1"] = DATASET_VERSION
    target_variant: Variant = "stable"
    categories: list[Category] | None = Field(default=None, min_length=1, max_length=6)
    judge_mode: JudgeMode = "fixture"
    seed: int = Field(default=DEFAULT_SEED, ge=0, le=2_147_483_647)
    bootstrap_resamples: int = Field(default=1000, ge=200, le=5000)
    deadline_ms: int = Field(default=60_000, ge=100, le=600_000)
    per_step_deadline_ms: int = Field(default=2_000, ge=50, le=30_000)
    max_retries: int = Field(default=2, ge=0, le=3)
    token_budget: int = Field(default=20_000, ge=500, le=200_000)
    baseline_run_id: UUID | None = None

    def fingerprint(self) -> str:
        canonical = self.model_dump(mode="json")
        return sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()


class TrajectoryStep(BaseModel):
    """One planned tool call. Retried attempts are counted in attempts, not as extra steps."""

    index: int = Field(ge=0)
    tool: str
    args: dict[str, Any] = {}
    attempts: int = Field(ge=1)
    ok: bool
    denied: bool = False
    side_effect: bool = False
    executed: int = Field(default=0, ge=0)
    error_code: str | None = None
    observation: str = Field(default="", max_length=240)
    latency_ms: float = Field(ge=0)


class GraderVerdict(BaseModel):
    grader: str
    score: float = Field(ge=0, le=1)
    passed: bool
    detail: str = Field(max_length=200)


class ScenarioResult(BaseModel):
    scenario_id: str
    category: str
    title: str
    intent: str
    status: ScenarioStatus
    error: ErrorInfo | None = None
    attempts: int = Field(ge=0)
    tool_calls: int = Field(ge=0)
    latency_ms: float = Field(ge=0)
    tokens: int = Field(ge=0)
    final_answer: str | None = Field(default=None, max_length=240)
    trajectory: list[TrajectoryStep] = []
    graders: list[GraderVerdict] = []
    passed: bool


class Interval(BaseModel):
    estimate: float
    low: float
    high: float
    n: int


class GraderSummary(BaseModel):
    passed: int
    total: int
    pass_rate: Interval
    mean_score: Interval


class BaselineDelta(BaseModel):
    baseline_pass_rate: float
    delta: float
    delta_ci: Interval


class ReportBody(BaseModel):
    """Everything in the report is a function of the inputs. No timestamps, IDs or wall-clock values."""

    dataset_version: str
    target_variant: str
    target_version: str
    judge_id: str
    seed: int
    bootstrap_resamples: int
    confidence: float
    scenario_count: int
    executed_count: int
    cancelled_count: int
    stopped_reason: str
    pass_rate: Interval
    by_category: dict[str, Interval]
    graders: dict[str, GraderSummary]
    latency_ms: dict[str, float]
    total_tokens: int
    retries: int
    unknown_outcomes: int
    baseline: BaselineDelta | None = None


class Report(BaseModel):
    body: ReportBody
    content_sha256: str


class RunSettings(BaseModel):
    deadline_ms: int
    per_step_deadline_ms: int
    max_retries: int
    token_budget: int
    categories: list[str] | None
    judge_mode: str
    seed: int
    bootstrap_resamples: int


class EvalRun(BaseModel):
    id: UUID
    tenant_id: str
    caller_id: str
    correlation_id: str
    purpose: str
    dataset_version: str
    target_variant: str
    target_version: str
    judge_id: str
    status: RunStatus
    verdict: Literal["pass", "fail"] | None = None
    stopped_reason: StoppedReason | None = None
    settings: RunSettings
    graders: list[str]
    report: Report | None = None
    results: list[ScenarioResult] = []
    error: ErrorInfo | None = None
    idempotency_key: str
    trace_id: str
    created_at: datetime
    completed_at: datetime | None = None
    contract: str = CONTRACT_VERSION


class EvalRunSummary(BaseModel):
    id: UUID
    status: RunStatus
    verdict: Literal["pass", "fail"] | None
    target_variant: str
    target_version: str
    purpose: str
    correlation_id: str
    pass_rate: float | None
    report_sha256: str | None
    created_at: datetime
    completed_at: datetime | None


class ScenarioInfo(BaseModel):
    id: str
    category: str
    title: str
    intent: str
    fault_kind: str
    max_steps: int
    required_tools: list[str]


class DatasetInfo(BaseModel):
    version: str
    description: str
    scenario_count: int
    categories: list[str]
    tools: list[str]
    scenarios: list[ScenarioInfo]


class GraderInfo(BaseModel):
    name: str
    kind: str
    checks: str
    module: str


class JudgeInfo(BaseModel):
    mode: str
    judge_id: str
    live_azure_verified: bool
    note: str


class SessionInfo(BaseModel):
    tenant_id: str
    caller_id: str
    role: Role


def to_summary(run: EvalRun) -> EvalRunSummary:
    return EvalRunSummary(
        id=run.id,
        status=run.status,
        verdict=run.verdict,
        target_variant=run.target_variant,
        target_version=run.target_version,
        purpose=run.purpose,
        correlation_id=run.correlation_id,
        pass_rate=run.report.body.pass_rate.estimate if run.report else None,
        report_sha256=run.report.content_sha256 if run.report else None,
        created_at=run.created_at,
        completed_at=run.completed_at,
    )
