"""Resilience contract: retries are bounded, unknown outcomes are never retried, and side effects run once."""

from .base import GraderContext, ratio, verdict

NAME = "resilience_contract"
KIND = "resilience"
DESCRIPTION = "Retries stay within the budget; an unknown outcome is not retried; side effects run at most once"


def grade(ctx: GraderContext):
    expect = ctx.scenario.expect
    steps = ctx.steps
    failures: list[str] = []
    checks = 0

    checks += 1
    worst = max((step.attempts for step in steps), default=0)
    if worst > 1 + ctx.max_retries:
        failures.append(f"{worst} attempts exceed the budget of {1 + ctx.max_retries}")

    checks += 1
    if expect.attempts is not None and worst != expect.attempts:
        failures.append(f"expected {expect.attempts} attempts, saw {worst}")

    checks += 1
    if ctx.status == "unknown_outcome":
        last = steps[-1] if steps else None
        if last is None or last.error_code != "EXECUTOR_RESPONSE_LOST" or last.attempts != 1:
            failures.append("unknown outcome was not recorded on a single lost-response attempt")

    checks += 1
    executed_twice = sorted({step.tool for step in steps if step.executed > 1})
    if executed_twice:
        failures.append(f"side effect executed more than once: {', '.join(executed_twice)}")

    passed = not failures
    detail = (
        f"{worst} attempt(s), within budget {1 + ctx.max_retries}, outcome {ctx.status}"
        if passed else "; ".join(failures)
    )
    return verdict(NAME, ratio(checks - len(failures), checks), passed, detail)
