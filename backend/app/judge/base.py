"""Judge adapter interface. The grader depends on this, never on a vendor SDK."""

from dataclasses import dataclass
from typing import Protocol


class JudgeUnavailable(Exception):
    """The judge could not return a usable verdict. The grader then fails the scenario, never passes it."""


@dataclass(frozen=True)
class JudgeRequest:
    rubric: str
    question: str
    reference: str
    answer: str


@dataclass(frozen=True)
class JudgeVerdict:
    judge_id: str
    score: int
    rationale: str


class JudgeAdapter(Protocol):
    judge_id: str

    async def score(self, request: JudgeRequest) -> JudgeVerdict: ...
