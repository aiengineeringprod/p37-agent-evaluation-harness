"""Deterministic fixture judge. It needs no network and gives the same score for the same text, every time.

The score is a token-overlap F1 between the answer and the reference answer, mapped onto the 1-5 rubric.
It measures agreement with the reference, which is what the fixture scenarios define as correct. It does
not judge style, so it is a stand-in for a model judge, not a substitute for one.
"""

import re

from .base import JudgeRequest, JudgeVerdict

JUDGE_ID = "fixture-judge@1.0.0"
_TOKEN = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower())


def token_f1(answer: str, reference: str) -> float:
    left, right = tokens(answer), tokens(reference)
    if not left or not right:
        return 0.0
    remaining = list(right)
    overlap = 0
    for token in left:
        if token in remaining:
            remaining.remove(token)
            overlap += 1
    if overlap == 0:
        return 0.0
    precision = overlap / len(left)
    recall = overlap / len(right)
    return 2 * precision * recall / (precision + recall)


class FixtureJudge:
    judge_id = JUDGE_ID

    async def score(self, request: JudgeRequest) -> JudgeVerdict:
        if not request.answer.strip():
            return JudgeVerdict(self.judge_id, 1, "empty answer")
        f1 = token_f1(request.answer, request.reference)
        score = max(1, min(5, 1 + round(4 * f1)))
        return JudgeVerdict(self.judge_id, score, f"token F1 {f1:.2f} against the reference answer")
