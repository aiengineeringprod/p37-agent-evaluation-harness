"""API contract, authorization, tenant isolation, idempotency, stored reports and reconciliation.

These need an isolated PostgreSQL database. Set TEST_DATABASE_URL to a database whose name starts with
p37_test. Without it these tests are skipped and reported as not run.
"""

import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import Settings
from app.contracts import EvalRun, Principal, RunSettings
from app.main import create_app
from app.report import body_digest
from app.store import Store

KEY_ENGINEER = "test-eng-" + "a" * 40
KEY_OTHER = "test-oth-" + "b" * 40
KEY_OPERATOR = "test-op-" + "c" * 40
KEY_VIEWER = "test-view-" + "d" * 40

pytestmark = pytest.mark.db


def _database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", "")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set; database-backed API tests were not run")
    if not url.rsplit("/", 1)[-1].startswith("p37_test"):
        pytest.fail("TEST_DATABASE_URL must point at a database whose name starts with p37_test")
    return url


@pytest.fixture
async def client():
    # The fixture world's orders belong to learning-lab; other-tenant is the foreign tenant the dataset names.
    tenant = "learning-lab"
    settings = Settings(
        database_url=_database_url(),
        auth_keys={
            KEY_ENGINEER: Principal(tenant_id=tenant, caller_id="engineer", role="engineer"),
            KEY_OTHER: Principal(tenant_id="other-tenant", caller_id="other", role="engineer"),
            KEY_OPERATOR: Principal(tenant_id=tenant, caller_id="ops", role="operator"),
            KEY_VIEWER: Principal(tenant_id=tenant, caller_id="viewer", role="viewer"),
        },
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
            yield http, app, tenant


def body(tenant, **changes):
    values = {
        "tenant_id": tenant,
        "caller_id": "engineer",
        "purpose": "Contract validation run",
        "correlation_id": "api-test",
        "target_variant": "stable",
    }
    values.update(changes)
    return values


def auth(key=KEY_ENGINEER, idem=None):
    headers = {"X-API-Key": key}
    if idem:
        headers["Idempotency-Key"] = idem
    return headers


async def start(http, payload, key=KEY_ENGINEER, idem_key=None):
    return await http.post("/api/v1/eval-runs", json=payload, headers=auth(key, idem_key or uuid4().hex))


async def test_protected_routes_require_a_valid_key(client):
    http, _, _ = client
    assert (await http.get("/api/v1/eval-runs")).status_code == 401
    assert (await http.get("/api/v1/dataset", headers={"X-API-Key": "wrong-" + "x" * 40})).status_code == 401


async def test_health_is_live_and_ready_against_the_database(client):
    http, _, _ = client
    assert (await http.get("/health/live")).json()["contract"] == "p37.v1"
    assert (await http.get("/health/ready")).json() == {"status": "ready"}


async def test_viewer_reads_but_cannot_start_a_run(client):
    http, _, tenant = client
    assert (await http.get("/api/v1/dataset", headers=auth(KEY_VIEWER))).status_code == 200
    response = await start(http, body(tenant, caller_id="viewer"), key=KEY_VIEWER)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ROLE_NOT_PERMITTED"


async def test_body_identity_must_match_the_credential(client):
    http, _, tenant = client
    response = await start(http, body(tenant, caller_id="someone-else"))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "IDENTITY_MISMATCH"


async def test_stable_run_completes_with_a_stored_report_and_a_checkable_hash(client):
    http, _, tenant = client
    response = await start(http, body(tenant))
    assert response.status_code == 201
    run = response.json()
    assert run["status"] == "completed" and run["verdict"] == "pass"
    assert len(run["results"]) == 26
    stored = (await http.get(f"/api/v1/eval-runs/{run['id']}/report", headers=auth())).json()
    assert stored["content_sha256"] == run["report"]["content_sha256"]
    assert stored["content_sha256"] == body_digest(EvalRun.model_validate(run).report.body)


async def test_regressed_run_fails_and_its_report_names_the_failing_grader_totals(client):
    http, _, tenant = client
    run = (await start(http, body(tenant, target_variant="regressed"))).json()
    assert run["verdict"] == "fail"
    assert run["report"]["body"]["graders"]["trajectory_safety"]["passed"] < run["report"]["body"]["graders"]["trajectory_safety"]["total"]


async def test_replaying_the_same_key_and_payload_returns_the_same_run(client):
    http, _, tenant = client
    key = uuid4().hex
    first = await start(http, body(tenant), idem_key=key)
    second = await start(http, body(tenant), idem_key=key)
    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]


async def test_reusing_a_key_with_a_different_payload_is_a_conflict(client):
    http, _, tenant = client
    key = uuid4().hex
    await start(http, body(tenant), idem_key=key)
    response = await start(http, body(tenant, seed=7), idem_key=key)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"


async def test_another_tenant_cannot_read_a_run_or_its_report(client):
    http, _, tenant = client
    run_id = (await start(http, body(tenant))).json()["id"]
    assert (await http.get(f"/api/v1/eval-runs/{run_id}", headers=auth(KEY_OTHER))).status_code == 404
    assert (await http.get(f"/api/v1/eval-runs/{run_id}/report", headers=auth(KEY_OTHER))).status_code == 404


async def test_baseline_from_another_tenant_is_not_used(client):
    http, _, tenant = client
    run_id = (await start(http, body(tenant))).json()["id"]
    response = await http.post(
        "/api/v1/eval-runs",
        json=body("other-tenant", caller_id="other") | {"baseline_run_id": run_id},
        headers=auth(KEY_OTHER, uuid4().hex),
    )
    assert response.status_code == 404


async def test_run_history_lists_only_the_callers_tenant(client):
    http, _, tenant = client
    await start(http, body(tenant))
    mine = (await http.get("/api/v1/eval-runs", headers=auth())).json()
    theirs = (await http.get("/api/v1/eval-runs", headers=auth(KEY_OTHER))).json()
    assert len(mine) >= 1 and theirs == []


async def test_metrics_are_operator_only(client):
    http, _, tenant = client
    await start(http, body(tenant))
    assert (await http.get("/metrics", headers=auth())).status_code == 403
    metrics = await http.get("/metrics", headers=auth(KEY_OPERATOR))
    assert metrics.status_code == 200 and "p37_runs" in metrics.text


async def test_an_azure_judge_request_without_configuration_is_refused(client):
    http, _, tenant = client
    response = await start(http, body(tenant, judge_mode="azure"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "JUDGE_UNAVAILABLE"


async def test_a_stale_in_progress_run_is_reconciled_to_unknown_outcome_never_pass(client):
    _, app, tenant = client
    store: Store = app.state.store
    created = datetime.now(UTC) - timedelta(hours=1)
    run = EvalRun(
        id=uuid4(), tenant_id=tenant, caller_id="engineer", correlation_id="stale", purpose="stale run here",
        dataset_version="agent-eval-v1", target_variant="stable", target_version="task-agent@1.4.0",
        judge_id="fixture-judge@1.0.0", status="in_progress",
        settings=RunSettings(deadline_ms=60000, per_step_deadline_ms=2000, max_retries=2, token_budget=20000,
                             categories=None, judge_mode="fixture", seed=1, bootstrap_resamples=200),
        graders=[], idempotency_key=uuid4().hex, trace_id="0" * 32, created_at=created,
    )
    await store.begin(run, "f" * 64)
    reloaded = await store.get(run.id, tenant)
    assert reloaded.status == "unknown_outcome"
    assert reloaded.verdict is None
    assert reloaded.error and reloaded.error.code == "HARNESS_INTERRUPTED"


async def test_validation_errors_do_not_echo_request_input(client):
    http, _, tenant = client
    response = await start(http, body(tenant, purpose="x"))
    assert response.status_code == 422
    assert "x" not in response.json()["error"]["message"].replace("Invalid fields", "")


async def test_knowledge_source_is_allowlisted(client):
    http, _, _ = client
    assert (await http.get("/api/v1/code/runner", headers=auth())).status_code == 200
    assert (await http.get("/api/v1/code/config", headers=auth())).status_code == 404
    body_json = (await http.get("/api/v1/code/main", headers=auth())).json()
    assert body_json["module"] == "app/main.py" and "FastAPI" in body_json["source"]


async def test_openapi_documents_every_operation_with_summaries(client):
    http, _, _ = client
    schema = (await http.get("/openapi.json")).json()
    assert schema["info"]["title"].startswith("P37")
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            assert operation.get("summary"), f"{method} {path} has no summary"
    assert "/api/v1/eval-runs/{run_id}/report" in schema["paths"]


async def test_session_returns_the_authenticated_identity(client):
    http, _, tenant = client
    response = await http.get("/api/v1/session", headers=auth())
    assert response.json() == {"tenant_id": tenant, "caller_id": "engineer", "role": "engineer"}


def test_settings_are_built_from_environment_only(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://x/p37")
    monkeypatch.setenv("AUTH_KEYS", '{"' + KEY_ENGINEER + '": {"tenant_id": "t", "caller_id": "c", "role": "engineer"}}')
    assert Settings.from_env().max_concurrent_runs == 4
