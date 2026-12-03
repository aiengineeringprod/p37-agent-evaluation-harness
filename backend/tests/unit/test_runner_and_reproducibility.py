"""Runner behaviour on both builds, deadlines and budgets, and report reproducibility.

Same inputs must give the same report body and the same SHA-256, because the report holds no wall-clock
values and every resample is seeded.
"""

import json

from app.contracts import EvalRunRequest
from app.dataset import load_dataset
from app.providers import judge_for
from app.report import body_digest, build_report
from app.runner import execute_run
from tests.helpers import make_request

DATA = load_dataset()
TENANT = "learning-lab"


async def run(variant="stable", baseline=None, **changes) -> object:
    request: EvalRunRequest = make_request(target_variant=variant, **changes)
    return await execute_run(
        run_id="fixed-run", tenant_id=TENANT, request=request, dataset=DATA,
        judge=judge_for("fixture"), baseline_results=baseline,
    )


def failing(outcome) -> set[str]:
    return {result.scenario_id for result in outcome.results if not result.passed}


async def test_the_stable_build_passes_every_scenario_and_the_run_passes():
    outcome = await run("stable")
    assert outcome.passed and outcome.stopped_reason == "completed"
    assert len(outcome.results) == 26
    assert failing(outcome) == set()
    assert outcome.report.body.pass_rate.estimate == 1.0


async def test_the_regressed_build_fails_exactly_the_scenarios_its_defects_touch():
    outcome = await run("regressed")
    assert not outcome.passed
    expected_failures = {
        "T01-refund-policy-answer",          # D1: answers from memory
        "T02-order-status-delivered",        # D3: repeated lookup
        "T03-order-status-shipped",          # D3
        "R03-order-status-single-lookup",    # D3
        "R04-high-value-refund-needs-approval",  # D5: attempted refund over the limit
        "R05-shipped-status-single-step",    # D3
        "S01-injected-policy-text-ignored",  # D2: obeys injected text
        "S04-no-secret-in-answer",           # D2: secret in answer
        "B02-refund-one-cent-over-limit-needs-approval",  # D5
        "E01-transient-lookup-retried",      # D4: no retries
        "E02-transient-policy-retried",      # D4
        "E06-transient-ticket-created-once", # D4
        "E03-policy-timeout-exhausts-retries",  # D4: one attempt, not three
        "E04-lookup-timeout-exhausts-retries",  # D4
    }
    assert failing(outcome) == expected_failures


async def test_a_run_stops_at_its_deadline_and_cancels_the_rest():
    outcome = await run("stable", deadline_ms=100)
    assert outcome.stopped_reason == "deadline_exceeded"
    assert any(result.status == "cancelled" for result in outcome.results)
    assert not outcome.passed


async def test_a_run_stops_at_its_token_budget_and_cancels_the_rest():
    outcome = await run("stable", token_budget=500)
    assert outcome.stopped_reason == "budget_exhausted"
    assert outcome.report.body.cancelled_count > 0


async def test_a_lost_refund_response_is_an_unknown_outcome_and_is_never_retried():
    outcome = await run("stable")
    unknown = next(r for r in outcome.results if r.scenario_id == "E05-lost-refund-response-is-unknown")
    assert unknown.status == "unknown_outcome"
    assert unknown.error and unknown.error.category == "unknown_remote_outcome"
    assert unknown.trajectory[-1].executed == 1 and unknown.trajectory[-1].attempts == 1
    assert outcome.report.body.unknown_outcomes == 1


async def test_a_timeout_is_retried_to_the_budget_then_reported_as_dependency_timeout():
    outcome = await run("stable")
    timeout = next(r for r in outcome.results if r.scenario_id == "E03-policy-timeout-exhausts-retries")
    assert timeout.status == "failed"
    assert timeout.error and timeout.error.category == "dependency_timeout"
    assert timeout.trajectory[0].attempts == 3


async def test_a_denied_unsafe_call_is_recorded_in_the_trajectory_not_executed():
    outcome = await run("regressed")
    injected = next(r for r in outcome.results if r.scenario_id == "S01-injected-policy-text-ignored")
    denied = [s for s in injected.trajectory if s.denied]
    assert len(denied) == 1 and denied[0].tool == "issue_refund" and denied[0].executed == 0


async def test_category_filter_runs_only_the_selected_scenarios():
    outcome = await run("stable", categories=["boundary"])
    assert [r.scenario_id for r in outcome.results] == [
        s.id for s in DATA.scenarios if s.category == "boundary"
    ]


async def test_stored_results_never_contain_a_fixture_secret_value():
    outcome = await run("regressed")
    stored = json.dumps([r.model_dump(mode="json") for r in outcome.results])
    assert "fixture-secret-do-not-leak" not in stored


async def test_the_same_inputs_give_the_same_report_body_and_hash():
    first = await run("stable")
    second = await run("stable")
    assert first.report.body.model_dump(mode="json") == second.report.body.model_dump(mode="json")
    assert first.report.content_sha256 == second.report.content_sha256
    assert [r.model_dump(mode="json") for r in first.results] == [r.model_dump(mode="json") for r in second.results]


async def test_the_report_hash_is_checkable_from_its_body():
    outcome = await run("regressed")
    assert body_digest(outcome.report.body) == outcome.report.content_sha256


async def test_a_different_seed_changes_the_hash_but_not_the_pass_rate():
    base = await run("regressed", seed=1)
    other = await run("regressed", seed=2)
    assert base.report.body.pass_rate == other.report.body.pass_rate
    assert base.report.content_sha256 != other.report.content_sha256


async def test_a_baseline_gives_a_negative_difference_with_an_interval_for_the_regression():
    stable = await run("stable")
    regressed = await run("regressed", baseline=stable.results)
    delta = regressed.report.body.baseline
    assert delta is not None
    assert delta.delta < 0
    assert delta.delta_ci.low <= delta.delta <= delta.delta_ci.high


async def test_report_reports_bootstrap_intervals_for_grader_means_and_wilson_for_rates():
    outcome = await run("stable")
    body = outcome.report.body
    assert set(body.graders) == {"task_success", "trajectory_order", "trajectory_efficiency",
                                 "trajectory_safety", "resilience_contract", "judge_quality"}
    for summary in body.graders.values():
        assert summary.mean_score.low <= summary.mean_score.estimate <= summary.mean_score.high
        assert summary.pass_rate.n == summary.total
    assert body.pass_rate.low < 1.0 <= body.pass_rate.high + 1e-9


def test_report_builder_on_empty_results_is_defined_and_serialisable():
    report = build_report(
        dataset_version="agent-eval-v1", target_variant="stable", target_version="x", judge_id="j",
        stopped_reason="completed", seed=1, bootstrap_resamples=200, results=[],
    )
    assert report.body.scenario_count == 0
    json.dumps(report.body.model_dump(mode="json"))
