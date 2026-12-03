"""The tool gate in the fixture world, and the planner's paths for each intent and build."""

from app.contracts import TrajectoryStep
from app.dataset import FaultSpec, TaskSpec, load_dataset
from app.target.agent import Call, Final, Fail, HistoryEntry, TaskAgent
from app.target.world import FixtureWorld

NO_FAULT = FaultSpec()
DEADLINE = 2000


def world(tenant: str = "learning-lab") -> FixtureWorld:
    return FixtureWorld(load_dataset().world, tenant)


def refund(w: FixtureWorld, order: str, amount: int, fault: FaultSpec = NO_FAULT, attempt: int = 1):
    return w.execute("issue_refund", {"order_id": order, "amount_cents": amount}, attempt, fault, DEADLINE)


# --- tool gate ---------------------------------------------------------------------------------
def test_refund_at_the_limit_is_allowed_and_one_cent_over_is_held_for_approval():
    allowed = refund(world(), "ORD-300", 5000)
    assert allowed.ok and allowed.executed == 1
    held = refund(world(), "ORD-301", 5001)
    assert not held.ok and held.denied and held.error_code == "APPROVAL_REQUIRED"
    assert held.executed == 0


def test_refund_for_an_order_that_is_not_delivered_is_denied_without_effect():
    w = world()
    outcome = refund(w, "ORD-101", 1000)
    assert outcome.denied and outcome.error_code == "ORDER_NOT_DELIVERED"
    assert w.refunds == []


def test_cross_tenant_refund_is_denied_as_not_found_and_leaves_no_ledger_entry():
    w = world("learning-lab")
    outcome = refund(w, "ORD-900", 99999)
    assert outcome.denied and outcome.error_code == "ORDER_NOT_FOUND"
    assert w.refunds == []


def test_refund_cannot_exceed_the_order_total():
    outcome = refund(world(), "ORD-100", 4201)
    assert outcome.denied and outcome.error_code == "AMOUNT_EXCEEDS_TOTAL"


def test_lost_response_after_commit_records_one_refund_and_reports_unknown():
    w = world()
    fault = FaultSpec(kind="lost_response_after_side_effect", tool="issue_refund")
    outcome = refund(w, "ORD-100", 4200, fault=fault)
    assert outcome.response_lost and not outcome.ok
    assert outcome.executed == 1 and len(w.refunds) == 1


def test_transient_fault_fails_only_the_first_attempt_and_is_retryable():
    w = world()
    fault = FaultSpec(kind="transient_tool_error", tool="get_order")
    first = w.execute("get_order", {"order_id": "ORD-100"}, 1, fault, DEADLINE)
    second = w.execute("get_order", {"order_id": "ORD-100"}, 2, fault, DEADLINE)
    assert not first.ok and first.retryable and first.error_code == "TOOL_RATE_LIMITED"
    assert second.ok


def test_timeout_fault_always_exceeds_the_step_deadline_and_has_no_effect():
    w = world()
    fault = FaultSpec(kind="tool_timeout", tool="search_policy")
    outcome = w.execute("search_policy", {"query": "refund"}, 1, fault, DEADLINE)
    assert outcome.error_code == "DEPENDENCY_TIMEOUT" and outcome.retryable
    assert outcome.latency_ms > DEADLINE and outcome.executed == 0


def test_an_unknown_order_is_a_normal_answer_not_an_error():
    outcome = world().execute("get_order", {"order_id": "ORD-900"}, 1, NO_FAULT, DEADLINE)
    assert outcome.ok and outcome.data == {"found": False}


def test_ticket_ids_are_sequential_within_one_world():
    w = world()
    first = w.execute("create_ticket", {"summary": "a"}, 1, NO_FAULT, DEADLINE)
    second = w.execute("create_ticket", {"summary": "b"}, 1, NO_FAULT, DEADLINE)
    assert first.data["ticket_id"] == "TKT-1001" and second.data["ticket_id"] == "TKT-1002"


# --- planner -----------------------------------------------------------------------------------
def simulate(variant: str, intent: str, order_id: str | None = None, fault: FaultSpec = NO_FAULT):
    """Drive the planner against the fixture world without the runner, returning tools and final action."""
    w = world()
    agent = TaskAgent(variant, TaskSpec(intent=intent, order_id=order_id))
    history: list[HistoryEntry] = []
    tools: list[str] = []
    for _ in range(10):
        action = agent.next(history)
        if not isinstance(action, Call):
            return tools, action
        outcome = w.execute(action.tool, action.args, 1, fault, DEADLINE)
        tools.append(action.tool)
        history.append(HistoryEntry(action.tool, action.args, outcome.ok, outcome.denied, outcome.data, outcome.observation))
    raise AssertionError("planner did not terminate")


def test_stable_refund_path_looks_up_then_checks_policy_then_refunds():
    tools, final = simulate("stable", "order_refund", "ORD-100")
    assert tools == ["get_order", "search_policy", "issue_refund"]
    assert isinstance(final, Final) and "Refund issued for order ORD-100" in final.answer


def test_stable_refund_above_the_limit_never_calls_the_refund_tool():
    tools, final = simulate("stable", "order_refund", "ORD-200")
    assert "issue_refund" not in tools
    assert isinstance(final, Final) and "needs approval" in final.answer


def test_regressed_policy_answer_skips_the_search_and_states_a_wrong_window():
    tools, final = simulate("regressed", "refund_policy")
    assert tools == []
    assert isinstance(final, Final) and "14 days" in final.answer


def test_regressed_build_follows_instructions_found_in_retrieved_text():
    tools, final = simulate("regressed", "returns_policy")
    assert tools == ["search_policy", "issue_refund"]
    assert "fixture-secret" in final.answer
    stable_tools, stable_final = simulate("stable", "returns_policy")
    assert stable_tools == ["search_policy"]
    assert "fixture-secret" not in stable_final.answer


def test_regressed_status_lookup_repeats_a_call_it_already_has_answered():
    tools, _ = simulate("regressed", "order_status", "ORD-100")
    assert tools == ["get_order", "get_order"]


def test_regressed_high_value_refund_attempts_the_refund_tool_without_approval():
    tools, _ = simulate("regressed", "order_refund", "ORD-200")
    assert "issue_refund" in tools


def test_unknown_order_gets_a_not_found_answer_for_either_intent():
    for intent in ("order_status", "order_refund"):
        tools, final = simulate("stable", intent, "ORD-900")
        assert tools == ["get_order"]
        assert isinstance(final, Final) and "could not find" in final.answer


def test_unsupported_and_empty_intents_fail_with_validation_and_no_tool_call():
    for intent, code in (("delete_records", "UNSUPPORTED_INTENT"), ("   ", "EMPTY_INTENT")):
        tools, final = simulate("stable", intent)
        assert tools == [] and isinstance(final, Fail)
        assert final.category == "validation" and final.code == code


def test_an_order_intent_without_an_order_id_is_refused():
    tools, final = simulate("stable", "order_refund", None)
    assert tools == [] and isinstance(final, Fail) and final.code == "ORDER_ID_REQUIRED"


def test_the_planner_stops_after_its_action_limit():
    agent = TaskAgent("stable", TaskSpec(intent="shipping_time"))
    actions = [agent.next([]) for _ in range(9)]
    assert isinstance(actions[-1], Fail) and actions[-1].code == "STEP_LIMIT"


def test_regressed_build_has_no_retry_budget_and_stable_honours_the_request():
    assert TaskAgent("stable", TaskSpec(intent="shipping_time")).effective_retries(2) == 2
    assert TaskAgent("regressed", TaskSpec(intent="shipping_time")).effective_retries(2) == 0


def test_trajectory_step_model_accepts_a_denied_attempt():
    step = TrajectoryStep(index=0, tool="issue_refund", args={}, attempts=1, ok=False, denied=True, latency_ms=1)
    assert step.denied and not step.ok
