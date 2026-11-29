"""The evaluator's provider-outage guard (scripts/evaluate.py)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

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
