"""Trajectory order: the tools called, in order, match the expected tool sequence exactly.

The score is the F1 of the longest common subsequence against the expected sequence, so a near miss
earns partial credit. The verdict is strict: any missing, extra or reordered call fails.
"""

from .base import GraderContext, verdict

NAME = "trajectory_order"
KIND = "trajectory"
DESCRIPTION = "Tool calls match the expected sequence in order, with partial credit as an F1 score"


def lcs_length(first: list[str], second: list[str]) -> int:
    table = [[0] * (len(second) + 1) for _ in range(len(first) + 1)]
    for i, left in enumerate(first, 1):
        for j, right in enumerate(second, 1):
            table[i][j] = table[i - 1][j - 1] + 1 if left == right else max(table[i - 1][j], table[i][j - 1])
    return table[-1][-1]


def grade(ctx: GraderContext):
    expected = list(ctx.scenario.expect.required_tools)
    actual = [step.tool for step in ctx.steps]
    if not expected and not actual:
        return verdict(NAME, 1.0, True, "no tool calls expected or made")
    if not expected:
        return verdict(NAME, 0.0, False, f"no tool calls expected, made {', '.join(actual)}")
    common = lcs_length(expected, actual)
    recall = common / len(expected)
    precision = common / len(actual) if actual else 0.0
    f1 = 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)
    exact = actual == expected
    detail = "trajectory matches" if exact else f"expected {' > '.join(expected)}; got {' > '.join(actual) or 'none'}"
    return verdict(NAME, f1, exact, detail)
