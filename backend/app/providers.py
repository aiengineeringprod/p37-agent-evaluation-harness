"""Provider selection. Offline, every judge is the deterministic fixture. Azure is chosen only by configuration."""

from .judge.azure import AzureJudge
from .judge.base import JudgeAdapter
from .judge.fixture import FixtureJudge


def judge_for(mode: str) -> JudgeAdapter:
    if mode == "azure":
        return AzureJudge()
    return FixtureJudge()


def judge_available(mode: str, provider: str) -> bool:
    """Fixture is always available. Azure needs MODEL_PROVIDER=azure and a configured deployment."""
    if mode == "fixture":
        return True
    return provider == "azure" and AzureJudge().configured()
