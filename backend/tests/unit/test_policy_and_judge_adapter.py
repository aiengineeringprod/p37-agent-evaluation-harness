"""Role gate (deny by default) and the judge adapter boundary, including the Azure adapter's failure modes.

The Azure adapter is exercised only through httpx.MockTransport. No network call is made.
"""

import json

import httpx
import pytest

from app.config import Settings
from app.contracts import DomainError
from app.judge.azure import AzureJudge
from app.judge.base import JudgeRequest, JudgeUnavailable
from app.policy import ROLE_PERMISSIONS, allowed, authorize
from app.providers import judge_available, judge_for
from tests.helpers import principal

REQUEST = JudgeRequest(rubric="r", question="q", reference="ref", answer="ans")


@pytest.mark.parametrize(
    ("role", "permission", "expected"),
    [
        ("viewer", "read", True),
        ("viewer", "run", False),
        ("engineer", "run", True),
        ("engineer", "metrics", False),
        ("operator", "metrics", True),
    ],
)
def test_role_table_is_deny_by_default(role, permission, expected):
    assert allowed(principal(role), permission) is expected


def test_authorize_raises_a_403_with_a_fixed_code():
    with pytest.raises(DomainError) as error:
        authorize(principal("viewer"), "run")
    assert error.value.status == 403 and error.value.code == "ROLE_NOT_PERMITTED"
    assert set(ROLE_PERMISSIONS) == {"viewer", "engineer", "operator"}


def test_settings_refuse_short_or_placeholder_keys(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://x/p37")
    monkeypatch.setenv("AUTH_KEYS", json.dumps({"short": {"tenant_id": "t", "caller_id": "c", "role": "viewer"}}))
    with pytest.raises(ValueError):
        Settings.from_env()
    monkeypatch.setenv("AUTH_KEYS", json.dumps({"replace-" + "x" * 40: {"tenant_id": "t", "caller_id": "c", "role": "viewer"}}))
    with pytest.raises(ValueError):
        Settings.from_env()


def test_settings_refuse_an_unknown_model_provider(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://x/p37")
    monkeypatch.setenv("AUTH_KEYS", json.dumps({"k" * 40: {"tenant_id": "t", "caller_id": "c", "role": "viewer"}}))
    monkeypatch.setenv("MODEL_PROVIDER", "openai")
    with pytest.raises(ValueError):
        Settings.from_env()


def test_fixture_judge_is_always_available_and_azure_needs_configuration(monkeypatch):
    for name in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"):
        monkeypatch.delenv(name, raising=False)
    assert judge_available("fixture", "fixture")
    assert not judge_available("azure", "azure")
    assert not judge_available("azure", "fixture")
    assert judge_for("fixture").judge_id.startswith("fixture-judge")


def configure(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.invalid")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "placeholder-key-not-real")
    monkeypatch.setenv("AZURE_OPENAI_DEPLOYMENT", "judge-deployment")


def mock_client(reply_content: str, status: int = 200) -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"choices": [{"message": {"content": reply_content}}]}
        return httpx.Response(status, json=body)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_azure_judge_parses_a_valid_json_reply(monkeypatch):
    configure(monkeypatch)
    judge = AzureJudge(client=mock_client('{"score": 5, "rationale": "matches the reference"}'))
    verdict = await judge.score(REQUEST)
    assert verdict.score == 5 and verdict.rationale == "matches the reference"
    assert verdict.judge_id == "azure-judge:judge-deployment"


async def test_azure_judge_treats_malformed_or_out_of_range_replies_as_unavailable(monkeypatch):
    configure(monkeypatch)
    for reply in ("not json", '{"score": 9, "rationale": "x"}', '{"rationale": "no score"}'):
        with pytest.raises(JudgeUnavailable):
            await AzureJudge(client=mock_client(reply)).score(REQUEST)


async def test_azure_judge_treats_an_http_failure_as_unavailable(monkeypatch):
    configure(monkeypatch)
    with pytest.raises(JudgeUnavailable):
        await AzureJudge(client=mock_client("{}", status=503)).score(REQUEST)


async def test_azure_judge_refuses_to_run_without_configuration(monkeypatch):
    for name in ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "AZURE_OPENAI_DEPLOYMENT"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(JudgeUnavailable):
        await AzureJudge().score(REQUEST)
