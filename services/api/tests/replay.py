"""Offline replay of a captured live solve (tests/fixtures/four_topic_replay, extracted from the 2026-11-28 four-topic
evaluation evidence).

`ReplayProvider` answers each model request with the reply SoCLaaS actually returned for that call, in order (or
raises the failure that call actually had: timeout, connection). Everything else is the real code: gateway (repair,
retries, metering), orchestrator (selection, revisions, editor, examiner rounds, hints), tool checks and curriculum.
Recorded calls the replayed pipeline no longer makes (e.g. hints for a withheld attempt) are left unused; a request
for a different schema than the recording means the replay diverged, and it fails loudly.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.agents.orchestrator import Orchestrator
from app.config import Settings
from app.container import Container
from app.providers.base import ChatRequest, ChatResult, ProviderError, Usage
from app.providers.catalog import ModelCatalog

REPLAY_DIR = Path(__file__).resolve().parent / "fixtures" / "four_topic_replay"


class ReplayDiverged(AssertionError):
    pass


class ReplayProvider:
    name = "soclaas"

    def __init__(self, calls: list[dict[str, Any]]) -> None:
        self.calls = list(calls)
        self.requests: list[ChatRequest] = []

    async def chat(self, request: ChatRequest) -> ChatResult:
        self.requests.append(request)
        if not self.calls:
            raise ReplayDiverged(f"no recorded reply left for a {request.schema_name!r} request")
        call = self.calls.pop(0)
        if call["schema"] != request.schema_name:
            raise ReplayDiverged(f"recorded {call['schema']!r}, replay asked for {request.schema_name!r}")
        if call["outcome"] != "ok":
            raise ProviderError(call["outcome"].removeprefix("provider_"), f"replayed {call['outcome']}")
        usage = Usage(prompt_tokens=call["prompt_tokens"] or 0, completion_tokens=call["completion_tokens"] or 0)
        return ChatResult(content=call["content"], model=request.model, usage=usage,
                          finish_reason=call["finish_reason"], latency_ms=1)

    @property
    def unused(self) -> list[str]:
        return [c["schema"] for c in self.calls]

    async def aclose(self) -> None:
        return None


def load_run(n: int) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((REPLAY_DIR / f"run{n:02d}.json").read_text(encoding="utf-8"))
    return data


def replay_catalog() -> ModelCatalog:
    return ModelCatalog.model_validate(json.loads((REPLAY_DIR / "catalog.json").read_text(encoding="utf-8")))


def replay_settings(base: Settings, run: dict[str, Any]) -> Settings:
    """The test settings with the live run's solve settings (budgets, revisions, examiner, editor, timeouts)."""
    s = run["settings"]
    return base.model_copy(update={
        "question_budget_sgd": Decimal(s["question_budget_sgd"]), "solve_max_revisions": int(s["solve_max_revisions"]),
        "solve_critic_enabled": s["solve_critic_enabled"] == "True",
        "solve_editor_enabled": s["solve_editor_enabled"] == "True",
        "solve_escalate_thinking": s["solve_escalate_thinking"] == "True",
        "solve_time_budget_seconds": float(s["solve_time_budget_seconds"]),
        "solve_call_timeout_seconds": float(s["solve_call_timeout_seconds"]),
        "solve_geometry_thinking_first": s["solve_geometry_thinking_first"] == "True",
        "soclaas_max_retries": int(s["soclaas_max_retries"]),
        "daily_budget_sgd": Decimal(s["daily_budget_sgd"]),
        "restricted_budget_sgd": Decimal(s["restricted_budget_sgd"]),
        "warning_budget_sgd": Decimal(s["warning_budget_sgd"])})


def replay_orchestrator(c: Container) -> Orchestrator:
    from app.workers.solve_job import build_orchestrator

    return build_orchestrator(c)  # the production wiring, with the replayed settings
