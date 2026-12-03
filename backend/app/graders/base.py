"""Shared grader types. Each grader is one module exposing NAME, KIND, DESCRIPTION and grade(ctx).

Graders are pure functions of a finished scenario. The judge verdict is computed before grading and
passed in, so every grader stays deterministic and testable on fixed trajectories.
"""

from dataclasses import dataclass, field

from ..contracts import GraderVerdict, TrajectoryStep
from ..dataset import ScenarioSpec
from ..judge.base import JudgeVerdict


@dataclass(frozen=True)
class GraderContext:
    scenario: ScenarioSpec
    status: str
    error_category: str | None
    max_retries: int
    steps: list[TrajectoryStep]
    final_answer: str | None
    judge: JudgeVerdict | None = None
    notes: dict[str, str] = field(default_factory=dict)


def verdict(name: str, score: float, passed: bool, detail: str) -> GraderVerdict:
    return GraderVerdict(grader=name, score=round(max(0.0, min(1.0, score)), 4), passed=passed, detail=detail[:200])


def ratio(passed_checks: int, total_checks: int) -> float:
    return 1.0 if total_checks == 0 else passed_checks / total_checks
