"""Clarity fix after the teacher's gate-1 grades (2026-12-27). No database, no model calls.

The teacher found 17 of 22 gate-1 lessons clear (bar: 20). The fixture holds the 7 lessons named in the grades, as
gate-1 showed them (before) and as an offline repair written by hand (after): the presentation the new prompt rules
ask for. The repairs pass every deterministic presentation check; lesson 2 (hanoi-2025-chuyen/III.2) was not only
unclear but wrong, and the repair's answer is the reference's, which a brute force confirms.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from app.agents.orchestrator import solution_texts
from app.curriculum.policy import check_curriculum, load_policy
from app.solvers import prompts
from app.solvers.schemas import ModelSolution
from app.verification.style import angle_letter_notes, degree_notes, obvious_fact_notes, set_equation_notes
from app.verification.tables import case_list_notes

FIXTURE = Path(__file__).parent / "fixtures/clarity_2026_12_27/lessons.json"
DATA = json.loads(FIXTURE.read_text(encoding="utf-8"))
LESSONS = {lesson["lesson"]: lesson for lesson in DATA["lessons"]}


def after(n: int) -> ModelSolution:
    return ModelSolution.model_validate(LESSONS[n]["after"]["solution"])


def before(n: int) -> ModelSolution:
    parts = [{**p, "machine_answer": {"solutions": None, "value": None, "point": None}}
             for p in LESSONS[n]["before"]["parts"]]
    return ModelSolution.model_validate({"solved": True, "unsolved_reason_vi": None, "approach_vi": "x",
                                         "techniques": [], "parts": parts})


def presentation_notes(solution: ModelSolution) -> list[str]:
    return (degree_notes(solution) + angle_letter_notes(solution) + set_equation_notes(solution)
            + obvious_fact_notes(solution) + case_list_notes(solution))


def test_the_fixture_holds_the_seven_lessons_of_the_grades() -> None:
    assert sorted(LESSONS) == [1, 2, 6, 13, 17, 18, 20]
    assert {n: LESSONS[n]["id"] for n in LESSONS} == {
        1: "hanoi-2025-chuyen/V.1", 2: "hanoi-2025-chuyen/III.2", 6: "hcm-2025-chuyen/2b",
        13: "ptnk-2026-chuyen/5", 17: "angiang-2023-chuyen/3", 18: "ptnk-2026-chuyen/3",
        20: "phuyen-2023-chuyen/2b"}
    assert all("not a pipeline output" in lesson["after"]["author"] for lesson in DATA["lessons"])


@pytest.mark.parametrize("n", [1, 2, 6, 13, 17, 18, 20])
def test_every_repair_passes_every_deterministic_presentation_check(n: int) -> None:
    solution = after(n)
    assert presentation_notes(solution) == []
    report = check_curriculum(solution_texts(solution), [], [LESSONS[n]["topic"]], load_policy())
    assert report.findings == []


def test_repairs_are_shorter_and_one_idea_per_step() -> None:
    steps = {n: ([len(p.steps) for p in before(n).parts], [len(p.steps) for p in after(n).parts]) for n in LESSONS}
    assert steps == {1: ([11], [4]), 2: ([11], [9]), 6: ([8], [7]), 13: ([9, 33, 16], [2, 3, 4]),
                     17: ([6], [5]), 18: ([3, 3, 4], [2, 3, 5]), 20: ([14], [7])}
    longest = max(len(s) for n in LESSONS for p in after(n).parts for s in p.steps)
    assert longest <= 330


def test_the_gate1_digit_sum_of_100_gets_a_state_it_directly_note() -> None:
    notes = obvious_fact_notes(before(1))
    assert len(notes) == 1 and "bước 8" in notes[0] and "nêu thẳng" in notes[0]
    assert sum(len(obvious_fact_notes(before(n))) for n in LESSONS) == 1  # only lesson 1 did it


def test_digit_sums_of_large_numbers_and_direct_statements_pass() -> None:
    def one(step: str) -> ModelSolution:
        return ModelSolution.model_validate({
            "solved": True, "unsolved_reason_vi": None, "approach_vi": "x", "techniques": [],
            "parts": [{"label": "", "answer_kind": "proof", "final_answer_latex": "Vậy …",
                       "machine_answer": {"solutions": None, "value": None, "point": None}, "steps": [step]}]})

    assert obvious_fact_notes(one("Vì $123$ chia hết cho $3$ (vì $1 + 2 + 3 = 6$)."))
    assert obvious_fact_notes(one("$25$ không chia hết cho $9$ do $2 + 5 = 7$ không chia hết cho $9$."))
    assert obvious_fact_notes(one("$25$ không chia hết cho $9$ do 2 cộng 5 bằng 7.")) == []  # no formula to flag
    assert obvious_fact_notes(one("$2025$ chia hết cho $9$ vì $2 + 0 + 2 + 5 = 9$.")) == []  # 4 digits: standard
    assert obvious_fact_notes(one("$100$ không chia hết cho $3$.")) == []
    assert obvious_fact_notes(one("$100$ không chia hết cho $3$ (vì $1 + 2 = 3$).")) == []  # not its digits


def test_lesson_2_the_gate1_answer_was_wrong_and_the_repair_gives_the_reference() -> None:
    def good(m: Fraction, n: Fraction) -> bool:
        return all(v.denominator == 1 for v in (m + n + m * n, 1 / m + 1 / n + 1 / (m * n), m / n))

    rationals = {Fraction(p, q) for p in range(1, 13) for q in range(1, 13)}
    brute = {(m, n) for m in rationals for n in rationals if good(m, n)}
    reference = {(Fraction(1), Fraction(1)), (Fraction(1), Fraction(1, 2)), (Fraction(2), Fraction(1)),
                 (Fraction(2), Fraction(1, 3)), (Fraction(3), Fraction(1, 2))}
    assert brute == reference
    shown = {(Fraction(s["m"]), Fraction(s["n"])) for s in LESSONS[2]["before"]["answers"][0]["solutions"]}
    assert len(shown) == 5 and len(shown - reference) == 3 and not any(good(m, n) for m, n in shown - reference)
    final = after(2).parts[0].final_answer_latex
    for pair in ("(1; 1)", "(1; \\frac12)", "(2; 1)", "(2; \\frac13)", "(3; \\frac12)"):
        assert pair in final
    assert "Theo đề bài, $k = \\frac{m}{n}$" in after(2).parts[0].steps[0]  # uses m/n, assumes nothing on mn


def test_lesson_17_proves_the_conjugate_root_instead_of_quoting_it() -> None:
    text = " ".join(after(17).parts[0].steps)
    assert "Vi-ét" in text and "vô tỉ" in text and "(c - 5)\\sqrt{21}" in text
    assert "nghiệm liên hợp" not in text and "phải là $m-\\sqrt{n}$" not in text


def test_the_solve_prompt_carries_the_clarity_rules() -> None:
    text = prompts.solve_system(load_policy(), ["algebra", "number_theory", "combinatorics"], ["x"])
    for phrase in ("9. Clarity", "$25$ không chia hết cho $3$", "no digit sum", "about 12 steps",
                   "assume none it does not state", "satisfies EVERY condition", "never narrate the search",
                   "never\n  quote \"nghiệm liên hợp\" as a rule", "$z = \\frac{1}{y}$",
                   "Rational unknowns", "$A^4 - B^4 = (A - B)(A + B)(A^2 + B^2)$", "Double counting",
                   "add the same number to every\n  entry"):
        assert phrase in text, phrase


def test_the_regrade_pack_has_before_and_after_for_each_lesson() -> None:
    scripts = Path(__file__).resolve().parents[1] / "scripts"
    sys.path.insert(0, str(scripts))
    spec = importlib.util.spec_from_file_location("clarity_regrade_script", scripts / "clarity_regrade.py")
    assert spec and spec.loader
    module: Any = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    md, sheet = module.render(DATA)
    assert [row["lesson"] for row in sheet] == ["1", "2", "6", "13", "17", "18", "20"]
    assert [(row["steps_before"], row["steps_after"]) for row in sheet] == [
        ("11", "4"), ("11", "9"), ("8", "7"), ("58", "9"), ("6", "5"), ("10", "10"), ("14", "7")]
    # Lesson 18 keeps 10 steps but loses its nine-line and four-line case lists inside the steps.
    assert [(row["chars_before"], row["chars_after"]) for row in sheet] == [
        ("1291", "337"), ("1692", "1590"), ("1367", "1203"), ("6284", "1160"), ("719", "669"), ("4075", "1277"),
        ("1280", "842")]
    assert md.count("### BEFORE") == 7 and md.count("### AFTER") == 7
    assert md.count("**Correctness adjudication.**") == 1 and "written by hand, without a model call" in md
