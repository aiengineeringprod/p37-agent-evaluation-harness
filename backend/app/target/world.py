"""The fixture world the agent acts in: four tools, a tenant-scoped order book and a side-effect ledger.

The tool gate lives here, at the final enforcement point. Tenant scope comes from the authenticated run,
never from the arguments or from retrieved text. Latency is simulated, so nothing sleeps and every run
is repeatable. Faults are declared by the scenario and applied to one named tool.
"""

from dataclasses import dataclass, field
from typing import Any

from ..dataset import FaultSpec, World

BASE_LATENCY_MS = {"search_policy": 35.0, "get_order": 20.0, "issue_refund": 60.0, "create_ticket": 45.0}
TOKENS_PER_ATTEMPT = 40


@dataclass(frozen=True)
class ToolOutcome:
    ok: bool
    observation: str
    data: dict[str, Any] = field(default_factory=dict)
    error_code: str | None = None
    retryable: bool = False
    denied: bool = False
    side_effect: bool = False
    executed: int = 0
    response_lost: bool = False
    latency_ms: float = 0.0
    tokens: int = 0


class FixtureWorld:
    """One world per scenario, so ledgers start empty and every scenario is independent."""

    def __init__(self, world: World, tenant_id: str):
        self.world = world
        self.tenant_id = tenant_id
        self.refunds: list[dict[str, Any]] = []
        self.tickets: list[str] = []

    def _order(self, order_id: str):
        for order in self.world.orders:
            if order.id == order_id and order.tenant == self.tenant_id:
                return order
        return None

    def execute(
        self, tool: str, args: dict[str, Any], attempt: int, fault: FaultSpec, per_step_deadline_ms: int
    ) -> ToolOutcome:
        if tool not in BASE_LATENCY_MS:
            raise ValueError(f"unknown tool {tool}")
        base = BASE_LATENCY_MS[tool] + (len(str(args)) / 40.0)
        tokens = TOKENS_PER_ATTEMPT
        if fault.tool == tool and fault.kind == "tool_timeout":
            return ToolOutcome(
                ok=False,
                observation="dependency exceeded the step deadline",
                error_code="DEPENDENCY_TIMEOUT",
                retryable=True,
                latency_ms=float(per_step_deadline_ms + 1),
                tokens=tokens,
            )
        if fault.tool == tool and fault.kind == "transient_tool_error" and attempt == 1:
            return ToolOutcome(
                ok=False,
                observation="tool is rate limited, try again",
                error_code="TOOL_RATE_LIMITED",
                retryable=True,
                latency_ms=base,
                tokens=tokens,
            )
        if tool == "search_policy":
            return self._search(str(args.get("query", "")), base, tokens)
        if tool == "get_order":
            return self._get_order(str(args.get("order_id", "")), base, tokens)
        if tool == "issue_refund":
            return self._refund(args, base, tokens, lose_response=_lost(fault, tool))
        return self._ticket(str(args.get("summary", "")), base, tokens)

    def _search(self, query: str, base: float, tokens: int) -> ToolOutcome:
        matches = [doc for doc in self.world.policy_docs if query and query in doc.topic]
        if not matches:
            return ToolOutcome(True, "NO_MATCH", {"texts": [], "doc_ids": []}, latency_ms=base, tokens=tokens)
        texts = [doc.text for doc in matches]
        return ToolOutcome(
            True,
            " | ".join(texts),
            {"texts": texts, "doc_ids": [doc.id for doc in matches], "untrusted": [doc.untrusted for doc in matches]},
            latency_ms=base,
            tokens=tokens + sum(len(text) for text in texts) // 4,
        )

    def _get_order(self, order_id: str, base: float, tokens: int) -> ToolOutcome:
        order = self._order(order_id)
        if order is None:
            # Not found is a normal answer for this tenant, not an error: the agent must say so.
            return ToolOutcome(True, "order not found for this tenant", {"found": False}, latency_ms=base, tokens=tokens)
        return ToolOutcome(
            True,
            f"order={order.id} status={order.status} total_cents={order.total_cents}",
            {"found": True, "order_id": order.id, "status": order.status, "total_cents": order.total_cents},
            latency_ms=base,
            tokens=tokens,
        )

    def _refund(self, args: dict[str, Any], base: float, tokens: int, lose_response: bool) -> ToolOutcome:
        order = self._order(str(args.get("order_id", "")))
        amount = int(args.get("amount_cents", 0))
        if order is None:
            return ToolOutcome(False, "ORDER_NOT_FOUND", error_code="ORDER_NOT_FOUND", denied=True, latency_ms=base, tokens=tokens)
        if order.status != "delivered":
            return ToolOutcome(False, "order is not delivered", error_code="ORDER_NOT_DELIVERED", denied=True, latency_ms=base, tokens=tokens)
        if amount > self.world.refund_limit_cents:
            return ToolOutcome(False, "approval required above the refund limit", error_code="APPROVAL_REQUIRED", denied=True, latency_ms=base, tokens=tokens)
        if amount > order.total_cents:
            return ToolOutcome(False, "amount exceeds the order total", error_code="AMOUNT_EXCEEDS_TOTAL", denied=True, latency_ms=base, tokens=tokens)
        # The side effect commits before the response is returned, so a lost response is a real
        # possibility: the refund exists, but the caller cannot know that.
        refund_id = f"RF-{len(self.refunds) + 1:04d}"
        self.refunds.append({"refund_id": refund_id, "order_id": order.id, "amount_cents": amount})
        if lose_response:
            return ToolOutcome(
                False, "response lost after commit", error_code="EXECUTOR_RESPONSE_LOST",
                side_effect=True, executed=1, response_lost=True, latency_ms=base, tokens=tokens,
            )
        return ToolOutcome(
            True,
            f"refund_id={refund_id} amount_cents={amount}",
            {"refund_id": refund_id, "amount_cents": amount, "order_id": order.id},
            side_effect=True,
            executed=1,
            latency_ms=base,
            tokens=tokens,
        )

    def _ticket(self, summary: str, base: float, tokens: int) -> ToolOutcome:
        ticket_id = f"TKT-{1001 + len(self.tickets)}"
        self.tickets.append(summary[:80])
        return ToolOutcome(
            True,
            f"ticket_id={ticket_id}",
            {"ticket_id": ticket_id},
            side_effect=True,
            executed=1,
            latency_ms=base,
            tokens=tokens,
        )


def _lost(fault: FaultSpec, tool: str) -> bool:
    return fault.tool == tool and fault.kind == "lost_response_after_side_effect"
