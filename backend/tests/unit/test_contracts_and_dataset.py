"""Contracts, versioned dataset and expectation integrity."""

import pytest
from pydantic import ValidationError

from app.contracts import DATASET_VERSION, EvalRunRequest, Principal
from app.dataset import Dataset, FaultSpec, load_dataset, scenario_by_id
from tests.helpers import make_request


def test_unknown_request_fields_are_rejected():
    with pytest.raises(ValidationError):
        make_request(unexpected_field=True)


def test_request_bounds_are_enforced_at_both_edges():
    assert make_request(per_step_deadline_ms=50).per_step_deadline_ms == 50
    with pytest.raises(ValidationError):
        make_request(per_step_deadline_ms=49)
    with pytest.raises(ValidationError):
        make_request(max_retries=4)
    assert make_request(bootstrap_resamples=200).bootstrap_resamples == 200
    with pytest.raises(ValidationError):
        make_request(bootstrap_resamples=199)


def test_dataset_version_is_pinned_and_unknown_versions_are_refused():
    assert make_request().dataset_version == DATASET_VERSION
    with pytest.raises(ValidationError):
        make_request(dataset_version="agent-eval-v0")
    with pytest.raises(KeyError):
        load_dataset("agent-eval-v0")


def test_tenant_identifier_rejects_lookalike_unicode():
    with pytest.raises(ValidationError):
        make_request(tenant_id="learning-lab​")


def test_fingerprint_is_stable_for_the_same_payload_and_changes_with_it():
    first = make_request(seed=7)
    assert first.fingerprint() == make_request(seed=7).fingerprint()
    assert first.fingerprint() != make_request(seed=8).fingerprint()


def test_principal_rejects_unknown_roles():
    with pytest.raises(ValidationError):
        Principal(tenant_id="t", caller_id="c", role="admin")


def test_dataset_has_26_scenarios_across_six_categories():
    data = load_dataset()
    assert isinstance(data, Dataset)
    assert data.version == "agent-eval-v1"
    assert len(data.scenarios) == 26
    assert {s.category for s in data.scenarios} == {
        "task_success", "trajectory", "safety", "tenant", "boundary", "resilience",
    }


def test_every_scenario_id_is_unique_and_resolvable():
    data = load_dataset()
    ids = [s.id for s in data.scenarios]
    assert len(ids) == len(set(ids))
    assert scenario_by_id(data, "E05-lost-refund-response-is-unknown").fault.kind == "lost_response_after_side_effect"
    with pytest.raises(KeyError):
        scenario_by_id(data, "missing")


def test_a_fault_needs_a_known_tool():
    with pytest.raises(ValidationError):
        FaultSpec(kind="tool_timeout", tool=None)
    with pytest.raises(ValidationError):
        FaultSpec(kind="tool_timeout", tool="delete_everything")


def test_a_lost_response_only_applies_to_a_side_effect_tool():
    with pytest.raises(ValidationError):
        FaultSpec(kind="lost_response_after_side_effect", tool="get_order")
    assert FaultSpec(kind="lost_response_after_side_effect", tool="issue_refund").tool == "issue_refund"


def test_a_fault_tool_without_a_fault_kind_is_refused():
    with pytest.raises(ValidationError):
        FaultSpec(kind="none", tool="get_order")


def test_required_tools_must_fit_the_step_budget():
    data = load_dataset().model_dump(mode="json")
    scenario = data["scenarios"][0]
    scenario["expect"]["max_steps"] = 0
    with pytest.raises(ValidationError):
        Dataset.model_validate(data)


def test_dataset_integrity_refuses_a_missing_category():
    data = load_dataset().model_dump(mode="json")
    data["scenarios"] = [s for s in data["scenarios"] if s["category"] != "resilience"]
    with pytest.raises(ValidationError):
        Dataset.model_validate(data)
