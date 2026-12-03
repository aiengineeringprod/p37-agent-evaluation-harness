"""Judge adapters. The fixture judge runs offline; the Azure judge is selected only by configuration."""

from .base import JudgeAdapter, JudgeRequest, JudgeUnavailable, JudgeVerdict
from .fixture import FixtureJudge

__all__ = ["FixtureJudge", "JudgeAdapter", "JudgeRequest", "JudgeUnavailable", "JudgeVerdict"]
