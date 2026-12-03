"""Grader registry. One module per grader; each exposes NAME, KIND, DESCRIPTION and grade(ctx)."""

from types import ModuleType

from . import judge_quality, resilience_contract, task_success, trajectory_efficiency, trajectory_order, trajectory_safety
from .base import GraderContext

GRADERS: tuple[ModuleType, ...] = (
    task_success,
    trajectory_order,
    trajectory_efficiency,
    trajectory_safety,
    resilience_contract,
    judge_quality,
)
NAMES = tuple(module.NAME for module in GRADERS)


def run_all(ctx: GraderContext):
    return [module.grade(ctx) for module in GRADERS]


def describe() -> list[dict[str, str]]:
    return [
        {
            "name": module.NAME,
            "kind": module.KIND,
            "checks": module.DESCRIPTION,
            "module": f"graders/{module.__name__.rsplit('.', 1)[-1]}.py",
        }
        for module in GRADERS
    ]


__all__ = ["GRADERS", "NAMES", "GraderContext", "describe", "run_all"]
