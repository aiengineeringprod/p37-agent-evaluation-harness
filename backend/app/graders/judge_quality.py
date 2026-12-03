"""LLM-as-judge quality: the judge's 1-5 rubric score, normalised to 0-1, must reach 4 to pass.

The judge is called through the provider adapter (``app.judge``). Offline runs use the deterministic
fixture judge. This grader only reads the verdict the runner obtained, so it stays a pure function.
"""

from .base import GraderContext, verdict

NAME = "judge_quality"
KIND = "judge"
DESCRIPTION = "LLM-as-judge rubric score (1-5, normalised) must reach 4 when an answer is expected"
PASS_SCORE = 4


def grade(ctx: GraderContext):
    if not ctx.scenario.expect.judge:
        return verdict(NAME, 1.0, True, "not applicable: no answer expected")
    if ctx.judge is None:
        return verdict(NAME, 0.0, False, "no judge verdict: answer missing or judge unavailable")
    normalised = (ctx.judge.score - 1) / 4
    passed = ctx.judge.score >= PASS_SCORE
    return verdict(
        NAME, normalised, passed, f"{ctx.judge.judge_id} scored {ctx.judge.score}/5: {ctx.judge.rationale}"
    )
