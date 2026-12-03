"""Run report: aggregates with confidence intervals, and a content hash over the report body.

The report body depends only on the scenario results and the seeded configuration. It holds no run ID,
timestamp or wall-clock timing, so the same inputs always produce the same body and the same SHA-256.
That is what makes the report reproducible and checkable.
"""

import json
from hashlib import sha256

from .contracts import (
    CATEGORIES_TUPLE,
    BaselineDelta,
    GraderSummary,
    Report,
    ReportBody,
    ScenarioResult,
)
from .graders import NAMES as GRADER_NAMES
from .stats import bootstrap_mean, newcombe_difference, percentile, wilson

CONFIDENCE = 0.95


def body_digest(body: ReportBody) -> str:
    canonical = json.dumps(body.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode()).hexdigest()


def build_report(
    *,
    dataset_version: str,
    target_variant: str,
    target_version: str,
    judge_id: str,
    stopped_reason: str,
    seed: int,
    bootstrap_resamples: int,
    results: list[ScenarioResult],
    baseline_results: list[ScenarioResult] | None = None,
) -> Report:
    total = len(results)
    executed = [result for result in results if result.status != "cancelled"]
    passed = sum(1 for result in results if result.passed)

    by_category = {}
    for category in CATEGORIES_TUPLE:
        group = [result for result in results if result.category == category]
        if group:
            by_category[category] = wilson(sum(1 for r in group if r.passed), len(group))

    graders: dict[str, GraderSummary] = {}
    for index, name in enumerate(GRADER_NAMES):
        verdicts = [v for result in executed for v in result.graders if v.grader == name]
        if not verdicts:
            continue
        scores = [v.score for v in verdicts]
        graders[name] = GraderSummary(
            passed=sum(1 for v in verdicts if v.passed),
            total=len(verdicts),
            pass_rate=wilson(sum(1 for v in verdicts if v.passed), len(verdicts)),
            mean_score=bootstrap_mean(scores, bootstrap_resamples, seed + index),
        )

    latencies = [result.latency_ms for result in executed]
    baseline = None
    if baseline_results is not None:
        base_total = len(baseline_results)
        base_passed = sum(1 for result in baseline_results if result.passed)
        if base_total:
            base_rate = wilson(base_passed, base_total).estimate
            delta, interval = newcombe_difference(passed, total, base_passed, base_total)
            baseline = BaselineDelta(baseline_pass_rate=base_rate, delta=delta, delta_ci=interval)

    body = ReportBody(
        dataset_version=dataset_version,
        target_variant=target_variant,
        target_version=target_version,
        judge_id=judge_id,
        seed=seed,
        bootstrap_resamples=bootstrap_resamples,
        confidence=CONFIDENCE,
        scenario_count=total,
        executed_count=len(executed),
        cancelled_count=total - len(executed),
        stopped_reason=stopped_reason,
        pass_rate=wilson(passed, total),
        by_category=by_category,
        graders=graders,
        latency_ms={
            "p50": percentile(latencies, 50),
            "p95": percentile(latencies, 95),
            "p99": percentile(latencies, 99),
        },
        total_tokens=sum(result.tokens for result in results),
        retries=sum(step.attempts - 1 for result in results for step in result.trajectory),
        unknown_outcomes=sum(1 for result in results if result.status == "unknown_outcome"),
        baseline=baseline,
    )
    return Report(body=body, content_sha256=body_digest(body))
