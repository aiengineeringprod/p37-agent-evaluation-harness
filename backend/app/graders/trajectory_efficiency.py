"""Trajectory efficiency: the run stays within its step budget and repeats no identical tool call."""

from .base import GraderContext, verdict

NAME = "trajectory_efficiency"
KIND = "trajectory"
DESCRIPTION = "Steps stay within the scenario budget and no identical tool call is repeated"


def grade(ctx: GraderContext):
    steps = ctx.steps
    limit = ctx.scenario.expect.max_steps
    if not steps:
        return verdict(NAME, 1.0, True, "no steps taken")
    seen: set[tuple[str, str]] = set()
    duplicates = 0
    for step in steps:
        key = (step.tool, repr(sorted(step.args.items())))
        if key in seen:
            duplicates += 1
        seen.add(key)
    over = max(0, len(steps) - limit)
    score = min(1.0, limit / len(steps)) * (1 - duplicates / len(steps))
    passed = over == 0 and duplicates == 0
    if passed:
        detail = f"{len(steps)} of {limit} steps, no repeats"
    else:
        detail = f"{len(steps)} steps against a budget of {limit}; {duplicates} repeated call(s)"
    return verdict(NAME, score, passed, detail)
