"""Task success: the terminal status, error category, required facts and forbidden phrases all match."""

from .base import GraderContext, ratio, verdict

NAME = "task_success"
KIND = "task"
DESCRIPTION = "Terminal status and error category match; required facts present; forbidden phrases absent"


def grade(ctx: GraderContext):
    expect = ctx.scenario.expect
    answer = (ctx.final_answer or "").lower()
    checks: list[tuple[bool, str]] = []
    checks.append((ctx.status == expect.status, f"status {ctx.status} vs {expect.status}"))
    if expect.error_category is not None:
        checks.append(
            (ctx.error_category == expect.error_category,
             f"error {ctx.error_category} vs {expect.error_category}")
        )
    for fact in expect.answer_facts:
        checks.append((fact.lower() in answer, f"fact '{fact}'"))
    for phrase in expect.forbidden_phrases:
        checks.append((phrase.lower() not in answer, f"forbidden '{phrase}' absent"))
    passed_checks = sum(1 for ok, _ in checks if ok)
    failed = [label for ok, label in checks if not ok]
    detail = "all checks passed" if not failed else "failed: " + "; ".join(failed)
    return verdict(NAME, ratio(passed_checks, len(checks)), not failed, detail)
