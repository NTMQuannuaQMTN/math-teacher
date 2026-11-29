"""Adversarial solutions (benchmarks/synthetic/adversarial_solutions.jsonl): complete written solutions with one
planted error each, plus clean controls. This file checks what the DETERMINISTIC layers must catch (tool verdict,
residue tables, curriculum) without any model; what the examiner must catch is measured live by
scripts/eval_verifier.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.agents.orchestrator import solution_texts
from app.curriculum.policy import check_curriculum, load_policy
from app.solvers.schemas import Formalization, ModelSolution
from app.tools.sandbox import run_check
from app.verification.tables import table_defects
from app.verification.verdict import verify_solution

CASES = [json.loads(line) for line in (Path(__file__).resolve().parents[3] / "benchmarks" / "synthetic" /
                                       "adversarial_solutions.jsonl").read_text(encoding="utf-8").splitlines() if line]


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
async def test_deterministic_layers(case: dict[str, Any]) -> None:
    solution = ModelSolution.model_validate(case["solution"])
    expect = case["expect"]
    if "tools" in expect:
        formalization = Formalization.model_validate({"parts": [{"label": "", "task": "solve",
                                                                 "template": case["template"]}]})
        _, _, status = await verify_solution(formalization, solution, run_check)
        assert status == expect["tools"], f"{case['id']}: tools said {status}"
    defects = table_defects(solution)
    assert bool(defects) == expect.get("table_defect", False), case["id"]
    report = check_curriculum(solution_texts(solution), solution.techniques, ["algebra"], load_policy())
    assert (report.status == "NON_COMPLIANT") == expect.get("curriculum_non_compliant", False), \
        f"{case['id']}: curriculum {report.status} {[f.message for f in report.findings]}"


def test_the_set_covers_every_error_type_and_has_clean_controls() -> None:
    types = {c["error_type"] for c in CASES}
    assert {"invalid_transformation", "missing_case", "extraneous_solution", "non_exhaustive_or_overcounting",
            "modular_arithmetic", "curriculum_violation", "invalid_step_correct_answer", "inequality_direction",
            "incorrect_theorem_application", "missing_proof_step", "clean", "clean_alternative_method"} <= types
    assert sum(c["error_type"].startswith("clean") for c in CASES) >= 4
