"""Fabricated verification targets: a formalizer guess must not become an authoritative check (verification.grounding).

SAVED records (fixtures/fabricated_targets/saved_cases.json, real model outputs of the 2026-12-08 capped launch
evaluation, with source hash and record ids):
- hanoi-2026/1 part 1: the repaired template `p = 12/125` (the question gives no such relation; the favourable values
  1, 5, 13, 25, 41, 61, 85, 113 give 8/125). Saved drafts answer 1/25, 12/125 (twice) and 8/125.
- ptnk-2026-chuyen/1 part b: the template guessed `r + s = 3` and left out "exactly one shared root" (which forces the
  shared root 3/2 and a + b = -3/4, so r + s = -3/2); its counterexample had a + b ≈ -22.16. Saved drafts conclude -3
  (examiner: error) and -3/2 (examiner: correct).
AUTHORED controls (written for these tests, never presented as model output) are marked `AUTHORED`.
Mathematics in the expectations is independent of the code under test (worked by hand, stated in each test).
"""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any

import pytest
import sympy as sp

from app.agents import orchestrator as orch
from app.agents.critic import CriticIssue, Critique
from app.diagnostics.evidence import digest
from app.solvers.schemas import Formalization, FormalizationReply, ModelSolution, ValueTemplate
from app.tools.sandbox import run_check
from app.verification import acceptance as acceptance_policy
from app.verification import grounding
from app.verification.verdict import QUARANTINE_VI, drop_invalid_templates, inherit_geometry, verify_solution

SAVED = json.loads((Path(__file__).parent / "fixtures/fabricated_targets/saved_cases.json")
                   .read_text(encoding="utf-8"))["cases"]
HANOI, PTNK = SAVED["hanoi-2026/1"], SAVED["ptnk-2026-chuyen/1"]


def saved_formalization(case: dict[str, Any], index: int) -> Formalization:
    """The formalization exactly as the orchestrator keeps it (schema split, geometry inheritance, invalid dropped)."""
    parsed, _ = FormalizationReply.model_validate_json(case["formalize_replies"][index]["text"]).split()
    assert parsed is not None
    return drop_invalid_templates(inherit_geometry(parsed))


def saved_solution(case: dict[str, Any], final_contains: str, part: int = 0) -> ModelSolution:
    (found,) = [a for a in case["attempts"] if final_contains in a["solution"]["parts"][part]["final_answer_latex"]][:1]
    return ModelSolution.model_validate(found["solution"])


def saved_critique(case: dict[str, Any], solution: ModelSolution) -> Critique | None:
    record = case["examiner_by_solution_digest"].get(digest(solution))
    return Critique.model_validate(record["critique"]) if record else None


async def check(form: Formalization, solution: ModelSolution, trust: Any = None) -> Any:
    return await verify_solution(form, solution, run_check, trust)


def attempt(solution: ModelSolution, verified: Any, critique: Critique | None = None) -> orch.Attempt:
    verdicts, evidence, status = verified
    return orch.Attempt(solution, verdicts, evidence, status, None, critique, [],
                        reviewed_digest=digest(solution) if critique else None)


def by_part(verdicts: list[Any]) -> dict[str, str]:
    return {v.label: v.status for v in verdicts}


HANOI_FORM = saved_formalization(HANOI, -1)  # the repair that wrote p = 12/125
HANOI_TRUST = grounding.assess(HANOI["problem_text"], HANOI_FORM)
PTNK_FORM = saved_formalization(PTNK, -1)
PTNK_TRUST = grounding.assess(PTNK["problem_text"], PTNK_FORM)


# --- 1. saved Hanoi formalization and repair -------------------------------------------------------------------------

def test_hanoi_invented_probability_is_quarantined_and_part_2_is_kept() -> None:
    template = HANOI_FORM.parts[0].template
    assert isinstance(template, ValueTemplate) and "12 / 125" in template.relations[0]
    assert not HANOI_TRUST["1"].trusted
    assert any("12 / 125" in r for r in HANOI_TRUST["1"].reasons)
    assert HANOI_TRUST["2"].trusted  # a + b + c = 0, a^2 + c^2 - 4bc - 2b + 2 = 0, M = abc: all written


async def test_hanoi_old_false_objection_is_reproduced_without_the_boundary() -> None:
    correct = saved_solution(HANOI, "frac{8}{125}")
    verdicts, evidence, _ = await check(HANOI_FORM, correct)  # the task-start behaviour (no trust)
    assert by_part(verdicts)["1)"] == "INCORRECT"
    assert any(e.data == {"computed": "12/125"} for e in evidence)


async def test_hanoi_8_over_125_is_not_refuted_and_12_over_125_is_not_verified() -> None:
    correct, wrong = saved_solution(HANOI, "frac{8}{125}"), saved_solution(HANOI, "frac{12}{125}")
    v_correct, v_wrong = await check(HANOI_FORM, correct, HANOI_TRUST), await check(HANOI_FORM, wrong, HANOI_TRUST)
    for verdicts, evidence, _ in (v_correct, v_wrong):
        assert by_part(verdicts)["1)"] == "UNVERIFIED"
        assert verdicts[0].reason_vi.startswith(QUARANTINE_VI)
        (quarantined,) = [e for e in evidence if e.part == "1)"]
        assert (quarantined.outcome, quarantined.strength, quarantined.data["quarantined"]) == (
            "inconclusive", "none", True)
    # no answer-level refutation of 8/125 and no positive verification of 12/125 against the invented reference
    assert v_correct[2] != "INCORRECT"


async def test_hanoi_invented_target_steers_neither_feedback_nor_ranking() -> None:
    correct, wrong = saved_solution(HANOI, "frac{8}{125}"), saved_solution(HANOI, "frac{12}{125}")
    a_correct = attempt(correct, await check(HANOI_FORM, correct, HANOI_TRUST))
    a_wrong = attempt(wrong, await check(HANOI_FORM, wrong, HANOI_TRUST), saved_critique(HANOI, wrong))
    feedback = orch.revision_feedback(a_correct)
    assert not any("12/125" in f or "Ý 1)" in f for f in feedback)
    assert not any(QUARANTINE_VI in f for f in feedback)
    # the saved 12/125 draft (examiner: contradiction 8/125 vs 12/125) no longer outranks the 8/125 draft
    assert a_correct.score() > a_wrong.score()


async def test_hanoi_saved_flawed_lessons_stay_withheld() -> None:
    wrong = saved_solution(HANOI, "frac{12}{125}")
    decision = attempt(wrong, await check(HANOI_FORM, wrong, HANOI_TRUST), saved_critique(HANOI, wrong)).acceptance()
    assert decision.reason == "blocking_findings" and decision.withheld  # the examiner's contradiction still blocks
    first = saved_solution(HANOI, "frac{1}{25}")  # part 2 answers M = -2; the givens force a = -3, b = 2, c = 1: -6
    verified = await check(HANOI_FORM, first, HANOI_TRUST)
    assert by_part(verified[0])["2)"] == "INCORRECT"
    assert attempt(first, verified).acceptance().reason == "answer_refuted"
    # the 8/125 draft: no examiner read it in the saved run (it was refuted), and its approach summary is
    # stale: removing the false objection does not make it acceptable
    correct = saved_solution(HANOI, "frac{8}{125}")
    decision = attempt(correct, await check(HANOI_FORM, correct, HANOI_TRUST)).acceptance()
    assert decision.reason == "unreviewed_quarantine" and decision.withheld


# --- 2. saved PTNK formalization ------------------------------------------------------------------------------------

def test_ptnk_guessed_target_and_missing_hypothesis_are_visible() -> None:
    assert not PTNK_TRUST["b"].trusted
    reasons = " ".join(PTNK_TRUST["b"].reasons)
    assert "r + s = 3" in reasons
    assert "đúng một nghiệm chung" in reasons  # the hypothesis left out is named, not silently dropped
    assert PTNK_TRUST["a"].trusted  # the written inequality; Δ > 0 of both written equations ("hai nghiệm phân biệt")


def test_ptnk_saved_counterexample_is_outside_the_original_problem() -> None:
    """Independent check: the saved witness (a ≈ -0.1214, b ≈ -22.04) does not satisfy 'exactly one shared root'
    (which needs the shared root 3/2: (2a - 2b)·t = 3a - 3b with a ≠ b, i.e. a + b = -3/4)."""
    feedback = PTNK["attempts"][0]["recorded_feedback"]
    witness = json.loads(next(f for f in feedback if "counterexample" in f).split(": ", 1)[1])["counterexample"]
    a, b, x = sp.Float(witness["a"]), sp.Float(witness["b"]), sp.Symbol("x")
    first = set(sp.Poly(x**2 + 2 * a * x + 3 * b, x).nroots())
    second = set(sp.Poly(x**2 + 2 * b * x + 3 * a, x).nroots())
    shared = [r for r in first if any(abs(r - s) < 1e-9 for s in second)]
    assert shared == [] and abs(float(a + b) + 0.75) > 20  # no shared root at all; a + b ≈ -22.16


async def test_ptnk_counterexample_drives_no_revision_and_part_a_keeps_its_check() -> None:
    solution = saved_solution(PTNK, "frac{3}{2}", part=1)
    old = attempt(solution, await check(PTNK_FORM, solution))
    assert any("counterexample" in f for f in orch.revision_feedback(old))  # the task-start behaviour
    verdicts, evidence, _ = await check(PTNK_FORM, solution, PTNK_TRUST)
    new = attempt(solution, (verdicts, evidence, "UNVERIFIED"))
    assert not any("counterexample" in f for f in orch.revision_feedback(new))
    assert by_part(verdicts) == {"a)": "PARTIALLY_VERIFIED", "b)": "UNVERIFIED"}  # part a: the inequality check holds
    assert [e.kind for e in evidence if e.part == "a)" and e.outcome == "confirmed"] == ["inequality"]


async def test_ptnk_wrong_minus_3_stays_rejectable_through_review() -> None:
    wrong = saved_solution(PTNK, "r+s = -3", part=1)
    verified = await check(PTNK_FORM, wrong, PTNK_TRUST)
    reviewed = attempt(wrong, verified, saved_critique(PTNK, wrong)).acceptance()
    assert reviewed.reason == "blocking_findings"  # the examiner's error on -3 (unchanged review path)
    assert attempt(wrong, verified).acceptance().reason == "unreviewed_quarantine"  # no examiner: still withheld
    correct = saved_solution(PTNK, "frac{3}{2}", part=1)
    clean = attempt(correct, await check(PTNK_FORM, correct, PTNK_TRUST), saved_critique(PTNK, correct))
    assert clean.acceptance().accepted  # the reviewed correct proof is still delivered, as in the saved run


# --- 3. positive controls (AUTHORED) ----------------------------------------------------------------------------------

def form(template: dict[str, Any], label: str = "", task: str = "solve") -> Formalization:
    return Formalization.model_validate({"parts": [{"label": label, "task": task, "template": template}]})


def solution(value: str | None = None, solutions: list[dict[str, str]] | None = None,
             kind: str = "solution_set", label: str = "") -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "x", "techniques": [],
        "parts": [{"label": label, "answer_kind": kind, "final_answer_latex": f"Vậy ${value or ''}$.",
                   "machine_answer": {"solutions": solutions, "value": value, "point": None}, "steps": ["x"]}]})


QUADRATIC = "Giải phương trình $x^2 - 5x + 6 = 0$."  # AUTHORED: roots 2 and 3
SOLVE = form({"kind": "solutions", "variables": ["x"], "equations": ["x^2 - 5*x + 6 = 0"]})
VALUE_TEXT = "Cho $x + y = 3$ và $xy = 1$. Tính $A = x^2 + y^2$."  # AUTHORED: A = 9 - 2 = 7
VALUE = form({"kind": "value", "variables": ["x", "y", "A"], "expression": "A",
              "relations": ["x + y = 3", "x*y = 1", "A = x^2 + y^2"]}, task="compute")


async def test_a_supported_equation_check_accepts_valid_roots_and_rejects_invalid_ones() -> None:
    trust = grounding.assess(QUADRATIC, SOLVE)
    assert trust[""].trusted
    good = await check(SOLVE, solution(solutions=[{"x": "2"}, {"x": "3"}]), trust)
    bad = await check(SOLVE, solution(solutions=[{"x": "2"}, {"x": "4"}]), trust)
    assert (good[2], bad[2]) == ("VERIFIED", "INCORRECT")


async def test_a_supported_value_is_computed_from_the_givens() -> None:
    trust = grounding.assess(VALUE_TEXT, VALUE)
    assert trust[""].trusted
    assert (await check(VALUE, solution("7", kind="value"), trust))[2] == "VERIFIED"
    assert (await check(VALUE, solution("5", kind="value"), trust))[2] == "INCORRECT"


@pytest.mark.parametrize("text, template", [
    ("Chứng minh rằng $(a+b)^2 = a^2 + 2ab + b^2$.",
     {"kind": "identity", "variables": ["a", "b"], "lhs": "(a+b)^2", "rhs": "a^2 + 2*a*b + b^2"}),
    ("Cho các số thực dương $a, b$. Chứng minh rằng $a^2 + b^2 \\ge 2ab$.",
     {"kind": "inequality", "variables": ["a", "b"], "statement": "a^2 + b^2 >= 2*a*b",
      "conditions": ["a > 0", "b > 0"]}),
])
async def test_explicit_identities_and_inequalities_keep_their_checks(text: str, template: dict[str, Any]) -> None:
    formalization = form(template, task="prove")
    trust = grounding.assess(text, formalization)
    assert trust[""].trusted
    verdicts, evidence, _ = await check(formalization, solution(kind="proof"), trust)
    assert verdicts[0].status == "PARTIALLY_VERIFIED" and evidence[0].outcome == "confirmed"


# --- 4. adversarial and boundary cases (AUTHORED) ---------------------------------------------------------------

@pytest.mark.parametrize("relations, why", [
    (["p = 1/125"], "uses a number of the question"),  # 125 appears in the question; the relation does not
    (["p = 8/125"], "even the right answer is not a written relation"),
])
def test_a_constant_target_is_never_grounded_by_shared_numerals(relations: list[str], why: str) -> None:
    template = {"kind": "value", "variables": ["p"], "expression": "p", "relations": relations}
    assert not grounding.assess(HANOI["problem_text"], form(template, "1)", "compute"))["1"].trusted, why


@pytest.mark.parametrize("relations, fragment", [
    (["a + b + c = 0", "a^2 + c^2 - 4*b*c - 2*b + 2 = 0", "M = a*b*c", "a > 0"], "a > 0"),  # added
    (["a + b + c = 0", "M = a*b*c"], "bỏ qua"),  # removed: the second written hypothesis
    (["a + b + c = 1", "a^2 + c^2 - 4*b*c - 2*b + 2 = 0", "M = a*b*c"], "a + b + c = 1"),  # changed
    (["a + b + c = 0", "a^2 + c^2 - 4*b*c - 2*b + 2 = 0", "M = -6"], "M = -6"),  # the answer pinned
])
def test_a_repair_that_changes_hypotheses_is_untrusted(relations: list[str], fragment: str) -> None:
    template = {"kind": "value", "variables": ["a", "b", "c", "M"], "expression": "M", "relations": relations}
    trust = grounding.assess(HANOI["problem_text"], form(template, "2)", "compute"))["2"]
    assert not trust.trusted and any(fragment in r for r in trust.reasons)


@pytest.mark.parametrize("label, relations", [
    ("2", ["a+b+c=0", "a^2+c^2-4*b*c-2*b+2=0", "M=a*b*c"]),  # label written without ")", no spaces
    ("(2)", ["0 = a + b + c", "2*a^2 + 2*c^2 - 8*b*c - 4*b + 4 = 0", "a*b*c = M"]),  # sides swapped, scaled
])
def test_equivalent_labels_and_notation_stay_trusted(label: str, relations: list[str]) -> None:
    template = {"kind": "value", "variables": ["a", "b", "c", "M"], "expression": "M", "relations": relations}
    assert grounding.assess(HANOI["problem_text"], form(template, label, "compute"))["2"].trusted


def test_renamed_variables_are_compared_by_their_written_names() -> None:
    text = "Cho phương trình $x^2 - 5x + 6 = 0$ có hai nghiệm $x_1, x_2$. Tính $A = x_1 + x_2$."  # AUTHORED
    template = {"kind": "value", "variables": ["x1", "x2", "A"], "expression": "A", "relations": ["A = x1 + x2"]}
    assert grounding.assess(text, form(template, task="compute"))[""].trusted


@pytest.mark.parametrize("text, template, fragment", [
    # a domain stated in words and dropped / invented
    ("Cho các số thực dương $a, b$. Chứng minh rằng $a^2 + b^2 \\ge 2ab$.",
     {"kind": "inequality", "variables": ["a", "b"], "statement": "a^2 + b^2 >= 2*a*b", "positive": True,
      "conditions": ["a > 1"]}, "a > 1"),
    ("Chứng minh rằng $a^2 + b^2 \\ge 2ab$.",
     {"kind": "inequality", "variables": ["a", "b"], "statement": "a^2 + b^2 >= 2*a*b", "positive": True},
     "dương"),
    # a written restriction (denominator) left out
    ("Cho $x \\ne 1$ thỏa mãn $\\frac{x^2-1}{x-1} = 3$. Tính $A = x$.",
     {"kind": "value", "variables": ["x", "A"], "expression": "A", "relations": ["A = x"]}, "bỏ qua"),
    # distinct roots stated, the template omits the condition
    ("Cho phương trình $x^2 - 2mx + m = 0$ ($m$ là tham số). Tìm $m$ để phương trình có hai nghiệm phân biệt "
     "$x_1, x_2$ thỏa mãn $x_1^2 + x_2^2 = 2$.",
     {"kind": "parameter", "variables": ["m"], "equation": "x^2 - 2*m*x + m = 0", "unknown": "x",
      "roots": ["x1", "x2"], "distinct": False, "property": ["x1^2 + x2^2 = 2"]}, "phân biệt"),
])
def test_omitted_or_invented_restrictions_are_untrusted(text: str, template: dict[str, Any], fragment: str) -> None:
    kind = "solve" if template["kind"] == "parameter" else ("prove" if template["kind"] == "inequality" else "compute")
    trust = grounding.assess(text, form(template, task=kind))[""]
    assert not trust.trusted and any(fragment in r for r in trust.reasons)


def test_a_restriction_inherited_from_the_stem_must_reach_the_subpart() -> None:
    text = ("Cho $a, b$ là các số thực thỏa mãn $a + b = 2$.\na) Tính $A = a + b$.\n"
            "b) Chứng minh rằng $ab \\le 1$.")  # AUTHORED
    kept = {"kind": "inequality", "variables": ["a", "b"], "statement": "a*b <= 1", "conditions": ["a + b = 2"]}
    lost = {"kind": "inequality", "variables": ["a", "b"], "statement": "a*b <= 1"}
    assert grounding.assess(text, form(kept, "b)", "prove"))["b"].trusted
    trust = grounding.assess(text, form(lost, "b)", "prove"))["b"]
    assert not trust.trusted and any("a+b=2" in r.replace(" ", "") for r in trust.reasons)


def test_an_unlocated_part_or_an_untranslatable_kind_stays_visibly_unsupported() -> None:
    text = "a) Tính $A = 1 + 1$.\nb) Tính $B = 2 + 2$."  # AUTHORED
    template = {"kind": "value", "variables": ["A"], "expression": "A", "relations": ["A = 1 + 1"]}
    assert not grounding.assess(text, form(template, "c)", "compute"))["c"].trusted
    count = {"kind": "count", "ranges": {"n": [0, 124]}, "conditions": ["n == 1"]}
    trust = grounding.assess(HANOI["problem_text"], form(count, "1)", "count"))["1"]
    assert not trust.trusted and trust.reasons


# --- 5. acceptance and isolation ------------------------------------------------------------------------------------

def test_quarantine_alone_grants_neither_acceptance_nor_trusted_reuse() -> None:
    quarantined = [{"part": "1)", "outcome": "inconclusive", "strength": "none", "data": {"quarantined": True}}]
    parts = [{"label": "1)", "answer_kind": "value"}]
    verdicts = [{"label": "1)", "status": "UNVERIFIED", "reason_vi": QUARANTINE_VI}]
    common: dict[str, Any] = {"solved": True, "status": "UNVERIFIED", "parts": parts, "verdicts": verdicts,
                              "evidence": quarantined, "reviewed_digest": None, "solution_digest": "d",
                              "curriculum_status": "COMPLIANT"}
    for examiner in ("unavailable", "earlier_version", "unknown"):
        decision = acceptance_policy._decide(findings=[], examiner=examiner, **common)
        assert decision.reason == "unreviewed_quarantine" and decision.withheld
        shown = acceptance_policy.presented({"solution": {"solved": True, "parts": [{"steps": ["x"]}]},
                                             "hints": [{"level": "concept", "text_vi": "x"}],
                                             "acceptance": decision.record()}, "UNVERIFIED", "COMPLIANT")
        assert not shown.trusted and shown.hints == [] and shown.result["solution"]["parts"] == []
    blocked = acceptance_policy._decide(findings=["Sai (Ý 1) bước 2)"], examiner="reviewed", **common)
    assert blocked.reason == "blocking_findings"  # genuine findings survive quarantine


def test_quarantined_evidence_is_not_an_answer_check() -> None:
    evidence = [{"part": "1)", "outcome": "inconclusive", "strength": "none", "data": {"quarantined": True}}]
    assert not acceptance_policy.answers_established([{"label": "1)", "answer_kind": "value"}],
                                                     [{"label": "1)", "reason_vi": "x"}], evidence)


def test_an_unexpected_network_call_fails_locally() -> None:
    from tests.conftest import LiveNetworkBlocked

    with pytest.raises(LiveNetworkBlocked):
        socket.create_connection(("1.2.3.4", 443), timeout=1)  # the SoCLaaS-style remote host is never reached


async def test_an_unrecorded_model_request_raises_instead_of_reaching_a_provider() -> None:
    """The orchestrator only talks to its gateway: a gateway that has no recorded response fails at once."""
    class NoProvider:
        catalog = None
        settings = None

        async def structured(self, **_: Any) -> Any:
            raise RuntimeError("unexpected model request: no recorded response (nothing transmitted)")

    orchestrator = orch.Orchestrator(NoProvider(), critic=False, editor=False)  # type: ignore[arg-type]
    outcome = orch.SolveOutcome(state=orch.SolveState.FORMALIZE, topics=["algebra"])
    with pytest.raises(RuntimeError, match="nothing transmitted"):
        await orchestrator.formalize(orch.SolveInput("Tính $1 + 1$.", ["algebra"], None), outcome)


def test_feedback_never_carries_a_quarantine_reason_even_with_trigger_words() -> None:
    from app.solvers.schemas import PartVerdict

    verdict = PartVerdict(label="1)", status="UNVERIFIED",
                          reason_vi=f"{QUARANTINE_VI} (chưa nêu / không khớp)")  # words feedback reacts to
    bare = attempt(solution("1", kind="value", label="1)"), ([verdict], [], "UNVERIFIED"))
    assert orch.revision_feedback(bare) == []


def test_a_trusted_refutation_still_withholds_and_examiner_issues_still_block() -> None:
    issue = CriticIssue(part="", step=1, severity="error", explanation_vi="Sai.")
    critique = Critique(verdict="has_issues", issues=[issue], confidence=1.0)
    sol = solution("7", kind="value")
    refuted = orch.Attempt(sol, [], [], "INCORRECT", None, None, [])
    assert refuted.acceptance().reason == "answer_refuted"
    flawed = orch.Attempt(sol, [], [], "VERIFIED", None, critique, [], reviewed_digest=digest(sol))
    assert flawed.acceptance().reason == "blocking_findings"
