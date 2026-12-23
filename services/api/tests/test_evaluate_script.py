"""The evaluator (scripts/evaluate.py): provider-outage guard, answer matching, and what each row records."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from app.container import Container
from tests.conftest import ScriptedProvider

_PATH = Path(__file__).resolve().parents[1] / "scripts" / "evaluate.py"
sys.path.insert(0, str(_PATH.parent))  # the script imports its sibling run_benchmark
_spec = importlib.util.spec_from_file_location("evaluate_script", _PATH)
assert _spec and _spec.loader
evaluate = importlib.util.module_from_spec(_spec)
sys.modules["evaluate_script"] = evaluate
_spec.loader.exec_module(evaluate)


def _row(state: str, error: str | None = None) -> dict[str, str | None]:
    return {"state": state, "error": error}


def test_provider_losses_are_set_aside_and_two_in_a_row_stop_the_run() -> None:
    guard = evaluate.ProviderGuard()
    assert guard.observe(_row("failed", "model_call_failed")) is True
    assert not guard.unhealthy
    assert guard.observe(_row("failed", "model_call_failed")) is True
    assert guard.unhealthy


def test_a_finished_solve_or_a_pipeline_failure_resets_the_count_and_is_kept() -> None:
    guard = evaluate.ProviderGuard()
    guard.observe(_row("failed", "model_call_failed"))
    assert guard.observe(_row("done")) is False
    assert guard.observe(_row("failed", "model_call_failed")) is True
    assert guard.observe(_row("failed", "invalid_model_output")) is False  # the pipeline's own failure counts
    assert not guard.unhealthy


def test_a_single_value_matches_as_a_value_or_as_a_one_element_set() -> None:
    from app.solvers.schemas import ModelSolution

    def solution(machine: dict[str, object]) -> ModelSolution:
        return ModelSolution.model_validate({
            "solved": True, "unsolved_reason_vi": None, "approach_vi": "…", "techniques": [],
            "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": "…", "steps": ["…"],
                       "machine_answer": {"solutions": None, "value": None, "point": None, **machine}}]})

    match = evaluate.answer_matches
    assert match({"value": "0"}, solution({"value": "0"}))
    assert match({"value": "0"}, solution({"solutions": [{"m": "0"}]}))
    assert not match({"value": "0"}, solution({"solutions": [{"m": "0"}, {"m": "1"}]}))
    assert not match({"value": "0"}, solution({"solutions": [{"m": "1"}]}))


async def test_each_row_records_the_label_and_the_lesson_a_student_would_get(container: Container,
                                                                             provider: ScriptedProvider) -> None:
    """A gate run is graded on what students would see (scripts/preview_gate.py), so every row carries it."""
    from app.agents.orchestrator import SolveInput
    from tests.test_solving import FORMAL_REPLY, GOOD, orchestrator

    provider.push(FORMAL_REPLY)
    provider.push(GOOD)
    outcome = await orchestrator(container).run_solve(SolveInput("Giải $x^2-5x+6=0$.", ["algebra"], None))
    shown = evaluate.presentation(outcome)
    assert shown["trust"] == "verified" and shown["trust_reasons"] == []
    assert shown["parts"] and shown["parts"][0]["steps"] and shown["parts"][0]["final_answer_latex"]
    row = evaluate.record({"id": "x", "topic": "algebra", "expected": {"variables": ["x"],
                                                                     "solutions": [["2"], ["3"]]}}, outcome, 1.0)
    assert row["correct"] is True and row["acceptance"] == "accepted" and row["trust"] == "verified"


def test_an_outcome_without_an_attempt_records_no_lesson() -> None:
    from types import SimpleNamespace

    assert evaluate.presentation(SimpleNamespace(best=None)) == {"trust": "none", "trust_reasons": [], "parts": None}
