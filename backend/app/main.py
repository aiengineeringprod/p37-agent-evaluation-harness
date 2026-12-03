import hmac
import logging
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy.exc import SQLAlchemyError

from . import dataset as dataset_module
from . import graders as grader_registry
from . import runner
from .config import Settings
from .contracts import (
    CONTRACT_VERSION,
    ERROR_TAXONOMY,
    JUDGE_FIXTURE_ID,
    DatasetInfo,
    DomainError,
    ErrorInfo,
    ErrorResponse,
    EvalRun,
    EvalRunRequest,
    EvalRunSummary,
    GraderInfo,
    JudgeInfo,
    Principal,
    Report,
    RunSettings,
    ScenarioInfo,
    TaxonomyEntry,
    to_summary,
)
from .policy import authorize
from .providers import judge_available, judge_for
from .store import Store
from .target.agent import TARGET_VERSIONS
from .telemetry import configure_tracing, run_duration, runs, tokens, tracer

logger = logging.getLogger("p37")
api_key = APIKeyHeader(name="X-API-Key", auto_error=False)
MAX_RUN_LIST = 20

SOURCE_MODULES = {
    "contracts": "contracts.py",
    "dataset": "dataset.py",
    "runner": "runner.py",
    "report": "report.py",
    "stats": "stats.py",
    "policy": "policy.py",
    "world": "target/world.py",
    "agent": "target/agent.py",
    "registry": "graders/__init__.py",
    "task_success": "graders/task_success.py",
    "trajectory_order": "graders/trajectory_order.py",
    "trajectory_efficiency": "graders/trajectory_efficiency.py",
    "trajectory_safety": "graders/trajectory_safety.py",
    "resilience_contract": "graders/resilience_contract.py",
    "judge_quality": "graders/judge_quality.py",
    "judge": "judge/fixture.py",
    "store": "store.py",
    "main": "main.py",
}


async def authenticate(request: Request, key: Annotated[str | None, Depends(api_key)]) -> Principal:
    if key:
        for configured, principal in request.app.state.settings.auth_keys.items():
            if hmac.compare_digest(key, configured):
                return principal
    raise DomainError(401, "AUTHENTICATION_REQUIRED", "Provide a valid X-API-Key")


Identity = Annotated[Principal, Depends(authenticate)]
IdempotencyKey = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=128, pattern=r"^[\w.-]+$")
]


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configured = settings or Settings.from_env()
        app.state.settings = configured
        app.state.store = Store(configured.database_url, configured.stale_after_seconds)
        app.state.active_runs = 0
        tracing = configure_tracing()
        try:
            await app.state.store.initialize()
            yield
        finally:
            await app.state.store.close()
            if tracing:
                tracing.shutdown()

    app = FastAPI(
        title="P37 | Agent Evaluation Harness",
        version="1.0.0",
        description=(
            "Runs a versioned scenario dataset against an agent build and scores every scenario with "
            "deterministic task-success and trajectory graders plus an LLM-as-judge rubric. Each run stores "
            "a report in PostgreSQL: pass rates and per-grader scores with Wilson and seeded-bootstrap "
            "confidence intervals, a baseline difference with a Newcombe interval, and a SHA-256 over the "
            "report body so the same inputs can be shown to give the same report. All operations require "
            "X-API-Key. Viewers read; engineers and operators start runs. POST uses Idempotency-Key. The "
            "agent and the default judge are deterministic fixtures, so no model or cloud call is made."
        ),
        lifespan=lifespan,
        responses={
            code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429, 500, 503)
        },
        swagger_ui_parameters={"persistAuthorization": False},
        openapi_tags=[
            {"name": "Evaluation", "description": "Start runs, read results, reports and the dataset."},
            {"name": "Contracts", "description": "Error taxonomy, grader registry and judge configuration."},
            {"name": "Operations", "description": "Health, readiness and operator metrics."},
            {"name": "Knowledge", "description": "Allowlisted learning source."},
            {"name": "Session", "description": "Authenticated identity."},
        ],
    )

    @app.middleware("http")
    async def correlation(request: Request, call_next):
        request.state.request_id = str(uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        return response

    def error_response(request: Request, status: int, code: str, message: str):
        return JSONResponse(
            status_code=status,
            content={
                "error": {"code": code, "message": message},
                "request_id": getattr(request.state, "request_id", str(uuid4())),
            },
        )

    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        logger.warning("request_rejected code=%s request_id=%s", exc.code, request.state.request_id)
        return error_response(request, exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Never echo request input: correlation text and purposes are user content.
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        logger.warning("validation_rejected request_id=%s", request.state.request_id)
        return error_response(request, 422, "VALIDATION_FAILED", f"Invalid fields: {fields}")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        logger.error("request_failed type=%s request_id=%s", type(exc).__name__, request.state.request_id)
        return error_response(request, 500, "INTERNAL_FAILURE", "See server logs using request_id")

    @app.get("/health/live", tags=["Operations"], summary="Process liveness")
    async def live() -> dict[str, str]:
        return {"status": "alive", "version": "1.0.0", "contract": CONTRACT_VERSION}

    @app.get("/health/ready", tags=["Operations"], summary="Database readiness")
    async def ready(request: Request) -> dict[str, str]:
        try:
            await request.app.state.store.ready()
        except (SQLAlchemyError, OSError, TimeoutError) as exc:
            logger.error("readiness_failed type=%s", type(exc).__name__)
            raise DomainError(503, "DATABASE_UNAVAILABLE", "Database is not ready") from exc
        return {"status": "ready"}

    @app.get("/api/v1/session", tags=["Session"], summary="Authenticated identity")
    async def session(principal: Identity) -> Principal:
        return principal

    @app.get(
        "/api/v1/dataset",
        response_model=DatasetInfo,
        tags=["Evaluation"],
        summary="Versioned scenario dataset",
        description="Lists every scenario in the current dataset version with its category, intent, fault and step budget.",
    )
    async def dataset_listing(principal: Identity) -> DatasetInfo:
        data = dataset_module.load_dataset()
        return DatasetInfo(
            version=data.version,
            description=data.description,
            scenario_count=len(data.scenarios),
            categories=list(dataset_module.CATEGORIES_TUPLE),
            tools=list(dataset_module.TOOLS),
            scenarios=[
                ScenarioInfo(
                    id=scenario.id,
                    category=scenario.category,
                    title=scenario.title,
                    intent=scenario.task.intent,
                    fault_kind=scenario.fault.kind,
                    max_steps=scenario.expect.max_steps,
                    required_tools=scenario.expect.required_tools,
                )
                for scenario in data.scenarios
            ],
        )

    @app.get(
        "/api/v1/graders",
        response_model=list[GraderInfo],
        tags=["Contracts"],
        summary="Grader registry: one module per grader",
    )
    async def graders(principal: Identity) -> list[GraderInfo]:
        return [GraderInfo(**entry) for entry in grader_registry.describe()]

    @app.get(
        "/api/v1/judge",
        response_model=JudgeInfo,
        tags=["Contracts"],
        summary="Judge configuration",
        description="The judge adapter in use. The fixture judge is the offline default; Azure is never verified here.",
    )
    async def judge_info(request: Request, principal: Identity) -> JudgeInfo:
        live = request.app.state.settings.model_provider == "azure"
        return JudgeInfo(
            mode="azure" if live else "fixture",
            judge_id=judge_for("azure").judge_id if live else JUDGE_FIXTURE_ID,
            live_azure_verified=False,
            note="Offline default. Live Azure OpenAI was not verified in this build.",
        )

    @app.get(
        "/api/v1/taxonomy",
        response_model=list[TaxonomyEntry],
        tags=["Contracts"],
        summary="Normalised error taxonomy",
    )
    async def taxonomy(principal: Identity) -> list[TaxonomyEntry]:
        return [
            TaxonomyEntry(category=category, retryable=retryable, http_status=status, meaning=meaning)
            for category, (retryable, status, meaning) in ERROR_TAXONOMY.items()
        ]

    @app.get("/metrics", tags=["Operations"], summary="Operator-only Prometheus metrics")
    async def metrics(principal: Identity) -> Response:
        authorize(principal, "metrics")
        return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    @app.post(
        "/api/v1/eval-runs",
        response_model=EvalRun,
        status_code=201,
        tags=["Evaluation"],
        summary="Run the scenario dataset against one agent build and store the report",
        description=(
            "Plans and executes every selected scenario with bounded retries, the run deadline and token "
            "budget; grades each one with the grader registry; and stores a report with confidence "
            "intervals. The baseline is baseline_run_id, or else the latest completed run on the same "
            "dataset in this tenant. Returns 201 for a new run and 200 with the same record when the same "
            "Idempotency-Key and payload are replayed. Returns 409 when the key is reused with a different "
            "payload. Requires the run permission."
        ),
        responses={201: {"description": "Run completed (verdict pass or fail)"}},
    )
    async def create_run(
        body: EvalRunRequest,
        request: Request,
        response: Response,
        principal: Identity,
        idempotency_key: IdempotencyKey,
    ) -> EvalRun:
        authorize(principal, "run")
        if body.tenant_id != principal.tenant_id or body.caller_id != principal.caller_id:
            raise DomainError(403, "IDENTITY_MISMATCH", "Tenant and caller must match the credential")
        if not judge_available(body.judge_mode, request.app.state.settings.model_provider):
            raise DomainError(422, "JUDGE_UNAVAILABLE", "The requested judge is not configured")
        state = request.app.state
        fingerprint = body.fingerprint()
        dataset = dataset_module.load_dataset(body.dataset_version)

        # Resolve the baseline before the run row exists, so a bad baseline leaves no orphan row.
        baseline = None
        if body.baseline_run_id is not None:
            baseline = await state.store.get(body.baseline_run_id, principal.tenant_id)
            if baseline.dataset_version != body.dataset_version:
                raise DomainError(422, "BASELINE_DATASET_MISMATCH", "Baseline uses another dataset version")
            if baseline.status != "completed":
                raise DomainError(409, "BASELINE_NOT_COMPLETED", "Baseline run has not completed")
        else:
            baseline = await state.store.latest_completed(principal.tenant_id, body.dataset_version)

        judge = judge_for(body.judge_mode)
        with tracer.start_as_current_span("eval.accept") as span:
            trace_id = f"{span.get_span_context().trace_id:032x}"
            run = EvalRun(
                id=uuid4(),
                tenant_id=principal.tenant_id,
                caller_id=principal.caller_id,
                correlation_id=body.correlation_id,
                purpose=body.purpose,
                dataset_version=body.dataset_version,
                target_variant=body.target_variant,
                target_version=TARGET_VERSIONS[body.target_variant],
                judge_id=judge.judge_id,
                status="in_progress",
                settings=RunSettings(
                    deadline_ms=body.deadline_ms,
                    per_step_deadline_ms=body.per_step_deadline_ms,
                    max_retries=body.max_retries,
                    token_budget=body.token_budget,
                    categories=body.categories,
                    judge_mode=body.judge_mode,
                    seed=body.seed,
                    bootstrap_resamples=body.bootstrap_resamples,
                ),
                graders=list(grader_registry.NAMES),
                idempotency_key=idempotency_key,
                trace_id=trace_id,
                created_at=datetime.now(UTC),
            )
            if state.active_runs >= state.settings.max_concurrent_runs:
                raise DomainError(429, "CAPACITY_EXHAUSTED", "Concurrent run limit reached; retry later")
            stored, created = await state.store.begin(run, fingerprint)
        if not created:
            response.status_code = 200
            response.headers["Location"] = f"/api/v1/eval-runs/{stored.id}"
            return stored

        state.active_runs += 1
        started = time.perf_counter()
        try:
            outcome = await runner.execute_run(
                run_id=str(run.id),
                tenant_id=principal.tenant_id,
                request=body,
                dataset=dataset,
                judge=judge,
                baseline_results=baseline.results if baseline else None,
            )
        except Exception:
            failed = run.model_copy(
                update={
                    "status": "unknown_outcome",
                    "error": ErrorInfo(
                        category="internal",
                        code="HARNESS_FAILURE",
                        message="Run stopped on an internal failure",
                        retryable=False,
                    ),
                    "completed_at": datetime.now(UTC),
                }
            )
            await state.store.finish(failed)
            raise
        finally:
            state.active_runs -= 1
        elapsed = time.perf_counter() - started

        final = run.model_copy(
            update={
                "status": "completed",
                "verdict": "pass" if outcome.passed else "fail",
                "stopped_reason": outcome.stopped_reason,
                "report": outcome.report,
                "results": outcome.results,
                "completed_at": datetime.now(UTC),
            }
        )
        await state.store.finish(final)
        runs.labels(variant=body.target_variant, verdict=final.verdict or "fail").inc()
        run_duration.labels(variant=body.target_variant).observe(elapsed)
        tokens.labels(variant=body.target_variant).inc(outcome.report.body.total_tokens)
        logger.info("run_finished id=%s variant=%s verdict=%s", final.id, body.target_variant, final.verdict)
        return final

    @app.get(
        "/api/v1/eval-runs",
        response_model=list[EvalRunSummary],
        tags=["Evaluation"],
        summary="Latest evaluation runs in the authenticated tenant",
        description=f"Summaries of the latest {MAX_RUN_LIST} runs, newest first, without per-scenario results.",
    )
    async def list_runs(request: Request, principal: Identity) -> list[EvalRunSummary]:
        return [to_summary(run) for run in await request.app.state.store.list(principal.tenant_id, MAX_RUN_LIST)]

    @app.get(
        "/api/v1/eval-runs/{run_id}",
        response_model=EvalRun,
        tags=["Evaluation"],
        summary="One run with trajectories, grader verdicts and the report",
    )
    async def get_run(run_id: UUID, request: Request, principal: Identity) -> EvalRun:
        return await request.app.state.store.get(run_id, principal.tenant_id)

    @app.get(
        "/api/v1/eval-runs/{run_id}/report",
        response_model=Report,
        tags=["Evaluation"],
        summary="The stored report and its content hash",
        description="The report body and the SHA-256 over its canonical JSON. Re-running with the same inputs gives the same hash.",
    )
    async def get_report(run_id: UUID, request: Request, principal: Identity) -> Report:
        run = await request.app.state.store.get(run_id, principal.tenant_id)
        if run.report is None:
            raise DomainError(409, "REPORT_NOT_READY", "The run has no report yet")
        return run.report

    @app.get(
        "/api/v1/code/{module}",
        tags=["Knowledge"],
        summary="Allowlisted learning source",
        description="Returns one allowlisted source file of this project. Configuration and secrets are never served.",
    )
    async def code(module: str, principal: Identity) -> dict[str, str]:
        if module not in SOURCE_MODULES:
            raise DomainError(404, "MODULE_NOT_FOUND", f"Choose one of: {', '.join(SOURCE_MODULES)}")
        path = Path(__file__).parent / SOURCE_MODULES[module]
        return {"module": f"app/{SOURCE_MODULES[module]}", "source": path.read_text()}

    return app


app = create_app()
