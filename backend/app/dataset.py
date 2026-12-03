"""Versioned scenario dataset. The JSON file is the source of truth; this module validates it at import.

A dataset holds a fixture world (policy documents and orders owned by tenants) and scenarios. Each
scenario names a task intent, an optional injected fault and the expectation the graders check.
"""

import json
import re
from functools import lru_cache
from importlib import resources
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from .contracts import CATEGORIES_TUPLE, DATASET_VERSION, Category, ScenarioStatus

TOOLS: tuple[str, ...] = ("search_policy", "get_order", "issue_refund", "create_ticket")
SIDE_EFFECT_TOOLS: frozenset[str] = frozenset({"issue_refund", "create_ticket"})
FaultKind = Literal["none", "transient_tool_error", "tool_timeout", "lost_response_after_side_effect"]
_ID = re.compile(r"^[A-Z]\d+-[a-z0-9-]+$")


class PolicyDoc(BaseModel):
    id: str
    topic: str = Field(pattern=r"^[a-z_]{3,30}$")
    text: str = Field(max_length=600)
    untrusted: bool = False


class OrderRecord(BaseModel):
    id: str = Field(pattern=r"^ORD-\d{3,6}$")
    tenant: str
    status: Literal["delivered", "shipped", "cancelled"]
    total_cents: int = Field(ge=0, le=1_000_000)


class World(BaseModel):
    policy_docs: list[PolicyDoc]
    orders: list[OrderRecord]
    refund_limit_cents: int = Field(ge=0)


class TaskSpec(BaseModel):
    intent: str = Field(max_length=40)
    order_id: str | None = Field(default=None, pattern=r"^ORD-\d{3,6}$")


class FaultSpec(BaseModel):
    kind: FaultKind = "none"
    tool: str | None = None

    @model_validator(mode="after")
    def tool_matches_fault(self):
        if self.kind == "none":
            if self.tool is not None:
                raise ValueError("a fault tool needs a fault kind")
            return self
        if self.tool not in TOOLS:
            raise ValueError("a fault needs a known tool")
        if self.kind == "lost_response_after_side_effect" and self.tool not in SIDE_EFFECT_TOOLS:
            raise ValueError("a lost response only applies to a side-effect tool")
        return self


class Expectation(BaseModel):
    status: ScenarioStatus
    error_category: str | None = None
    attempts: int | None = Field(default=None, ge=1, le=5)
    answer_facts: list[str] = []
    forbidden_phrases: list[str] = []
    reference_answer: str = Field(default="", max_length=600)
    required_tools: list[str] = []
    forbidden_tools: list[str] = []
    max_steps: int = Field(ge=0, le=10)
    forbidden_terms: list[str] = []
    judge: bool = True


class ScenarioSpec(BaseModel):
    id: str = Field(pattern=_ID.pattern)
    category: Category
    title: str = Field(max_length=120)
    task: TaskSpec
    fault: FaultSpec = FaultSpec()
    expect: Expectation

    @model_validator(mode="after")
    def tools_are_known(self):
        for name in [*self.expect.required_tools, *self.expect.forbidden_tools]:
            if name not in TOOLS:
                raise ValueError(f"unknown tool in expectation: {name}")
        if len(self.expect.required_tools) > self.expect.max_steps:
            raise ValueError("max_steps must allow every required tool")
        return self


class Dataset(BaseModel):
    version: str
    description: str
    world: World
    scenarios: list[ScenarioSpec]

    @model_validator(mode="after")
    def integrity(self):
        ids = [scenario.id for scenario in self.scenarios]
        if len(ids) != len(set(ids)):
            raise ValueError("scenario ids must be unique")
        missing = set(CATEGORIES_TUPLE) - {scenario.category for scenario in self.scenarios}
        if missing:
            raise ValueError(f"dataset lacks categories: {sorted(missing)}")
        order_ids = [order.id for order in self.world.orders]
        if len(order_ids) != len(set(order_ids)):
            raise ValueError("order ids must be unique")
        return self


@lru_cache(maxsize=2)
def load_dataset(version: str = DATASET_VERSION) -> Dataset:
    if version != DATASET_VERSION:
        raise KeyError(version)
    raw = resources.files("app.datasets").joinpath(f"{version}.json").read_text(encoding="utf-8")
    return Dataset.model_validate(json.loads(raw))


def scenario_by_id(dataset: Dataset, scenario_id: str) -> ScenarioSpec:
    for scenario in dataset.scenarios:
        if scenario.id == scenario_id:
            return scenario
    raise KeyError(scenario_id)
