"""Finite modular claims in solution steps (app/tools/modular.py, app/verification/modular_claims.py), offline.

Captured cases (tests/fixtures/modular_claims_2026_11_29/captured_lessons.json, saved diagnostic evidence of the dev
item haiphong-2025-chuyen-dubi/5a, reference answer 7):
- `effort_unspecified_withheld`: right answer 7, but step 6 "x^7 ≡ x^{-1} (mod 107)" and step 10 "với mọi
  x ∈ {2, …, 106}: P(x) ≡ -x^{-1} (mod 107)" are false (104 of the residues). The examiner missed them.
- `effort_medium_accepted`: right answer 7; step 3 asserts that x ↦ x^7 is a bijection of ℤ*_107 (true) with only
  "gcd(7, 106) = 1" as the reason. It was accepted.

What these tests can and cannot show:
- The deterministic part (refutation with counterexamples, exhaustive permutation checks, blocking defects) is fully
  demonstrated here.
- The examiner now receives tool notes and a rubric line about asserted lemmas. That the EXAMINER then reports the
  missing justification as a gap cannot be shown offline (replayed or scripted examiner replies prove nothing about
  a changed prompt): it is AWAITING LIVE VALIDATION. The tests only show what the examiner is sent.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.agents.critic import CRITIC_SYSTEM, critic_user
from app.agents.orchestrator import SolveInput
from app.container import Container
from app.diagnostics.evidence import digest
from app.solvers.schemas import ModelSolution
from app.tools import modular
from app.tools.checks import REGISTRY
from app.tools.modular import Domain, Unsupported, check_congruence, check_permutation
from app.tools.sandbox import run_check
from app.verification import acceptance, modular_claims
from tests.conftest import ScriptedProvider
from tests.test_acceptance import edit
from tests.test_api_solve import confirmed_question, drain
from tests.test_solving import orchestrator, reply

FIXTURE = Path(__file__).parent / "fixtures" / "modular_claims_2026_11_29" / "captured_lessons.json"
CAPTURED = json.loads(FIXTURE.read_text(encoding="utf-8"))
PROBLEM = CAPTURED["runs"]["effort_unspecified_withheld"]["problem_text"]
NO_TEMPLATE = reply({"parts": [{"label": "", "task": "compute", "template": None}]})
CORRECT = json.dumps({"verdict": "correct", "issues": [], "confidence": 0.9})


def defects_of(solution: ModelSolution) -> list[str]:
    return modular_claims.defects(modular_claims.analyse(solution))


def notes_of(solution: ModelSolution) -> list[str]:
    return modular_claims.examiner_notes(modular_claims.analyse(solution))


def lesson(name: str) -> ModelSolution:
    return ModelSolution.model_validate(CAPTURED["runs"][name]["final_solution"])


def steps_solution(*steps: str, answer: str = "7") -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Xét số dư.", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": f"Vậy số dư là ${answer}$.",
                   "machine_answer": {"solutions": None, "value": answer, "point": None}, "steps": list(steps)}]})


# --- 1. the exact checker -----------------------------------------------------------------------------------------

def test_the_captured_false_claim_is_refuted_with_a_counterexample() -> None:
    result = check_congruence("x^7", "x^(-1)", "x", 107, Domain.residues(107, exclude=[0]))
    assert (result.outcome, result.strength, result.checked, result.failures) == ("refuted", "exhaustive", 106, 104)
    assert result.witness == {"x": 2, "lhs": 21, "rhs": 54, "modulus": 107}
    assert pow(2, 7, 107) == 21 and pow(2, -1, 107) == 54  # the witness, recomputed independently


def test_the_correct_analogous_claims_are_confirmed() -> None:
    nonzero = Domain.residues(107, exclude=[0])
    assert check_congruence("x^105", "x^(-1)", "x", 107, nonzero).outcome == "confirmed"  # x^(p-2) is the inverse
    assert check_congruence("x^106", "1", "x", 107, nonzero).outcome == "confirmed"  # Fermat, checked exhaustively
    p = "1+x+x^2+x^3+x^4+x^5+x^6"
    assert check_congruence(p, "(x^7-1)/(x-1)", "x", 107, Domain.residues(107, exclude=[1])).outcome == "confirmed"


def test_division_keeps_its_poles_and_never_refutes_where_undefined() -> None:
    result = check_congruence("(1-x)/(x*(x-1))", "-1/x", "x", 107, Domain.residues(107))
    assert (result.outcome, result.checked, result.undefined) == ("confirmed", 105, 2)  # x ≡ 0, 1 not cancelled
    composite = check_congruence("x*x^(-1)", "1", "x", 12, Domain.interval(1, 11))
    assert (composite.outcome, composite.undefined) == ("confirmed", 7)  # only the 4 units of 12 are defined
    nowhere = check_congruence("x^(-1)", "1", "x", 12, Domain(tuple([2, 4, 6]), "{2, 4, 6}"))
    assert nowhere.outcome == "inconclusive"


@pytest.mark.parametrize(("modulus", "exponent"), [(107, 7), (11, 3), (11, 5), (13, 5), (13, 4), (7, 3), (15, 3),
                                                   (15, 2), (101, 10), (17, 3)])
def test_permutations_match_an_independent_count(modulus: int, exponent: int) -> None:
    units = [x for x in range(1, modulus) if __import__("math").gcd(x, modulus) == 1]
    truth = len({pow(x, exponent, modulus) for x in units}) == len(units)
    result = check_permutation(f"x^{exponent}", "x", modulus, Domain.residues(modulus, units=True))
    assert result.outcome == ("confirmed" if truth else "refuted")
    if not truth:
        a, b, image = result.witness["x1"], result.witness["x2"], result.witness["image"]
        assert a != b and pow(a, exponent, modulus) == pow(b, exponent, modulus) == image


def test_a_permutation_of_the_wrong_domain_is_refuted() -> None:
    outside = check_permutation("x+1", "x", 7, Domain.residues(7, units=True))  # 6 ↦ 0, not a unit
    assert outside.outcome == "refuted" and outside.witness["image"] == 0
    undefined = check_permutation("x^(-1)", "x", 12, Domain.interval(1, 11))
    assert undefined.outcome == "refuted" and undefined.witness["undefined"] is True


@pytest.mark.parametrize(("call", "message"), [
    (lambda: check_congruence("x", "1", "x", 1, Domain.interval(1, 2)), "modulus"),
    (lambda: check_congruence("x", "1", "x", 10**7, Domain.interval(1, 2)), "modulus"),
    (lambda: Domain.interval(0, 10**6), "too large"),
    (lambda: Domain.residues(10**6), "too large"),
    (lambda: Domain.interval(5, 1), "descending"),
    (lambda: check_congruence("x^100000", "1", "x", 7, Domain.interval(1, 6)), "exponent"),
    (lambda: check_congruence("x^(1/2)", "1", "x", 7, Domain.interval(1, 6)), "exponent|invalid expression"),
    (lambda: check_congruence("sin(x)", "1", "x", 7, Domain.interval(1, 6)), "unsupported"),
    (lambda: check_congruence("x+y", "1", "x", 7, Domain.interval(1, 6)), "unknown variable"),
    (lambda: check_congruence("__import__('os')", "1", "x", 7, Domain.interval(1, 6)), "."),
    (lambda: check_congruence("x", "1", "x", 7, None), "domain"),
])
def test_unsupported_inputs_and_limits_are_refused(call: Any, message: str) -> None:
    with pytest.raises(Unsupported, match=message):
        call()


async def test_the_registered_checks_run_in_the_sandbox() -> None:
    assert REGISTRY["modular_congruence"] is modular.registry_congruence
    refuted = await run_check("modular_congruence", {"variable": "x", "modulus": 107, "lhs": "x^7", "rhs": "x^(-1)",
                                                     "domain": {"kind": "residues", "exclude": [0]}})
    assert refuted["ok"] and refuted["result"]["outcome"] == "refuted"
    assert refuted["result"]["data"]["x"] == 2 and refuted["result"]["strength"] == "exhaustive"
    confirmed = await run_check("modular_permutation", {"variable": "x", "modulus": 107, "map": "x^7",
                                                        "domain": {"kind": "units"}})
    assert confirmed["result"]["outcome"] == "confirmed"
    bad = await run_check("modular_congruence", {"variable": "x", "modulus": 7, "lhs": "exec('1')", "rhs": "1",
                                                 "domain": {"kind": "units"}})
    assert bad["result"]["outcome"] == "inconclusive"  # never executed, never "confirmed"


# --- 2. reading the captured lessons -------------------------------------------------------------------------------

def test_the_withheld_lesson_s_false_claims_are_found() -> None:
    solution = lesson("effort_unspecified_withheld")
    analysis = modular_claims.analyse(solution)
    refuted = {(c.step, c.explicit): c for c in analysis.checks if c.outcome == "refuted"}
    assert set(refuted) == {(6, False), (9, False), (10, True)}  # step 5 (true once x ≢ 0) is NOT reported
    assert refuted[(10, True)].witness == {"x": 2, "lhs": 20, "rhs": 53, "modulus": 107}
    assert refuted[(6, False)].witness == {"x": 2, "lhs": 21, "rhs": 54, "modulus": 107}
    (defect,) = modular_claims.defects(analysis)  # only the explicitly quantified claim blocks
    assert defect.startswith(modular_claims.DEFECT_MARKER) and "bước 10" in defect and "104/105" in defect
    notes = modular_claims.examiner_notes(analysis)
    assert any("Bước 6" in n and "x^7 \\equiv x^{-1}" in n and "Nếu hiểu là với mọi" in n for n in notes)
    # The true steps are confirmed, not reported: Fermat (2, 4), the quotient (8), the numeric steps (20-22).
    confirmed = {c.step for c in analysis.checks if c.outcome == "confirmed"}
    assert {2, 4, 8, 20, 22} <= confirmed


def test_the_accepted_lesson_s_permutation_is_true_but_unargued() -> None:
    solution = lesson("effort_medium_accepted")
    analysis = modular_claims.analyse(solution)
    (perm,) = [c for c in analysis.checks if c.kind == "permutation"]
    assert (perm.step, perm.outcome, perm.checked, perm.justified) == (3, "confirmed", 106, False)
    assert "\\gcd(7,106)=1" in (perm.reason_given or "")  # the reason as written, for the examiner
    assert modular_claims.defects(analysis) == []  # nothing false: no deterministic block
    (note,) = modular_claims.examiner_notes(analysis)
    assert "ĐÚNG" in note and "không có lập luận" in note and "gap" in note


def test_a_lesson_with_an_invalid_injectivity_argument_gets_no_justification_note() -> None:
    """NOT a clean control (reviewed 2026-11-30): step 3 does contain an injectivity argument (from x^7 ≡ y^7), but it
    is INVALID — it claims the order of z "must be divisible by 106" (false: it divides 106) and relies on cyclic
    groups and element orders, beyond Grade 9. The justification note is about the PRESENCE of an argument only, so
    none is sent; judging the argument is the examiner's job (it reported both problems on this lesson)."""
    solution = lesson("temperature_02_withheld")
    analysis = modular_claims.analyse(solution)
    (perm,) = [c for c in analysis.checks if c.kind == "permutation"]
    assert perm.outcome == "confirmed" and perm.justified is True
    assert modular_claims.examiner_notes(analysis) == [] and defects_of(solution) == []


def test_other_captured_errors_are_out_of_scope_not_misreported() -> None:
    """Its final answer (100) contradicts its own steps (7): not a modular claim; nothing false is invented."""
    solution = lesson("temperature_06_withheld")
    assert defects_of(solution) == []
    assert all(c.outcome != "refuted" for c in modular_claims.analyse(solution).checks)


# --- 3. synthetic statements: other moduli, cases, hypotheses, unsupported forms --------------------------------

@pytest.mark.parametrize(("step", "outcome", "blocks"), [
    ("Vậy với mọi $x \\in \\{1, 2, \\dots, 106\\}$, ta có $x^{105} \\equiv x^{-1} \\pmod{107}$.", "confirmed", False),
    ("Với mọi $x \\in \\{1, 2, \\dots, 12\\}$, ta có $x^{5} \\equiv x^{-1} \\pmod{13}$.", "refuted", True),
    ("Với $x \\not\\equiv 0 \\pmod{13}$, ta có $x^{12} \\equiv 1 \\pmod{13}$.", "confirmed", False),
    ("Với $x \\not\\equiv 0 \\pmod{12}$, ta có $x^{2} \\equiv 1 \\pmod{12}$.", "refuted", True),
    ("Với $n \\equiv 2 \\pmod 3$, ta có $n^2 \\equiv 1 \\pmod 3$.", "confirmed", False),
    ("Với $n \\equiv 2 \\pmod 3$, ta có $n^2 \\equiv 2 \\pmod 3$.", "refuted", True),
    ("Với $n \\equiv 1 \\pmod 3$, ta có $n^2 + 2 \\equiv 0 \\pmod 9$.", "refuted", True),  # n = 1, 4, 7 (mod 9)
    ("Ta có $2^{7} \\equiv 20 \\pmod{107}$.", "refuted", True),  # numeric: 128 ≡ 21
    ("Ta có $2^{7} \\equiv 21 \\pmod{107}$.", "confirmed", False),
    ("Vì $\\gcd(3, 6) = 3$, ánh xạ $x \\mapsto x^3$ là một song ánh trên $\\mathbb{Z}_{7}^{*}$.", "refuted", True),
    ("Ánh xạ $x \\mapsto x^5$ là một hoán vị trên $\\mathbb{Z}_{13}^{*}$.", "confirmed", False),
])
def test_explicit_claims_on_other_moduli_and_exponents(step: str, outcome: str, blocks: bool) -> None:
    solution = steps_solution(step)
    checks = modular_claims.analyse(solution).checks
    assert checks and all(c.explicit for c in checks) and checks[-1].outcome == outcome
    assert bool(defects_of(solution)) is blocks


@pytest.mark.parametrize(("step", "reason"), [
    ("Giả sử $x^7 \\equiv 1 \\pmod{107}$.", "hypothesis or goal"),
    ("Nếu $n^2 \\equiv 2 \\pmod 3$ thì vô lý.", "hypothesis or goal"),
    ("Ta chứng minh $x^7 \\equiv 1 \\pmod{107}$ với mọi $x$.", "hypothesis or goal"),
    ("Có phải $x^7 \\equiv 7 \\pmod{107}$? Kiểm tra $x=2$ thấy không.", "retracted"),
    ("Với mọi $x \\in \\{1, 2, \\dots, p-1\\}$, ta có $x^{p-1} \\equiv 1 \\pmod p$.", "no modulus in the claim"),
    ("Ta có $\\prod_{x=1}^{106} x \\equiv -1 \\pmod{107}$.", "unsupported notation"),
    ("Ta có $a^7 \\equiv b^7 \\pmod{107}$.", "several variables"),
    ("Ta có $T \\equiv 7 \\pmod{107}$.", "names a specific quantity"),
    ("Ta có $x^{x} \\equiv 1 \\pmod{107}$ với mọi $x \\in \\{1, 2, \\dots, 106\\}$.", "unsupported expression"),
])
def test_statements_that_cannot_be_read_faithfully_are_skipped(step: str, reason: str) -> None:
    analysis = modular_claims.analyse(steps_solution(step))
    assert analysis.checks == [] and analysis.unsupported.get(reason, 0) >= 1


@pytest.mark.parametrize("step", [  # real sentences from saved attempts (2026-11-29): equations, not assertions
    "Ta biết rằng trong $\\mathbb{Z}_{107}$, phương trình $x^7 \\equiv 1 \\pmod{107}$ có bao nhiêu nghiệm?",
    "Điều này có nghĩa là $f(x) = \\frac{x^7-1}{x-1} \\equiv 0 \\pmod{107}$ chỉ khi $x^7 \\equiv 1 \\pmod{107}$.",
    "Để $P(x) \\equiv 0 \\pmod{107}$, ta cần $x^7 \\equiv 1 \\pmod{107}$.",
    "Điều này xảy ra vì có $x$ sao cho $x^7 \\equiv 1 \\pmod{107}$, tức là $x=1$.",
])
def test_equations_and_conditions_under_discussion_are_not_claims(step: str) -> None:
    solution = steps_solution("Xét đa thức $P(x) = 1+x+x^2+x^3+x^4+x^5+x^6$.", step)
    analysis = modular_claims.analyse(solution)
    assert analysis.checks == []  # skipped (as an equation/condition, or as a hypothesis such as "khi")
    assert analysis.unsupported.get("equation or condition", 0) + analysis.unsupported.get("hypothesis or goal", 0) >= 1
    assert modular_claims.examiner_notes(analysis) == []


@pytest.mark.parametrize("domain", ["\\{1, 3, \\dots, 10\\}", "\\{1, 2, \\dots, 2000000\\}", "\\{a, \\dots, b\\}"])
def test_an_unreadable_or_oversized_domain_is_never_guessed(domain: str) -> None:
    analysis = modular_claims.analyse(steps_solution(
        f"Với mọi $x \\in {domain}$, ta có $x^{{2}} \\equiv 3 \\pmod{{7}}$."))
    assert all(c.explicit is False for c in analysis.checks)  # never treated as the stated (explicit) domain
    assert defects_of(steps_solution(
        f"Với mọi $x \\in {domain}$, ta có $x^{{2}} \\equiv 3 \\pmod{{7}}$.")) == []


def test_a_named_definition_is_substituted_and_a_case_instance_is_not_a_constant() -> None:
    solution = steps_solution("Xét $P(x) = x^2 + 1$.", "Với $x = 1$, $P(1) = 2$.",
                              "Vậy với mọi $x \\in \\{0, 1, \\dots, 4\\}$, ta có $P(x) \\equiv x + 1 \\pmod{5}$.")
    (check,) = modular_claims.analyse(solution).checks
    assert check.explicit and check.outcome == "refuted" and check.witness["x"] == 2  # 5 ≡ 0 vs 3


# --- 4. the examiner's input (behaviour AWAITING LIVE VALIDATION) ------------------------------------------------

def test_the_examiner_is_sent_the_tool_notes_and_the_lemma_rule() -> None:
    wrong = lesson("effort_unspecified_withheld")
    withheld = critic_user(PROBLEM, wrong, notes_of(wrong))
    assert "Ghi chú của công cụ kiểm tra" in withheld and "x^7 \\equiv x^{-1}" in withheld and "SAI" in withheld
    accepted = critic_user(PROBLEM, lesson("effort_medium_accepted"), notes_of(lesson("effort_medium_accepted")))
    assert "không có lập luận chứng minh" in accepted and "ĐÚNG" in accepted
    clean = steps_solution("Ta có $x^2-5x+6=(x-2)(x-3)$.")
    plain = critic_user("Giải $x^2-5x+6=0$.", clean, notes_of(clean))
    assert "Ghi chú của công cụ" not in plain  # nothing to report: the prompt is as before
    assert "pivotal lemma" in CRITIC_SYSTEM and "gcd(k, p − 1) = 1" in CRITIC_SYSTEM
    assert "Fermat" not in CRITIC_SYSTEM and "Wilson" not in CRITIC_SYSTEM  # no rule about named theorems


# --- 5. the pipeline: acceptance, versions, edits, hints, cache, tutoring ----------------------------------------

async def _solve(container: Container, provider: ScriptedProvider, name: str, **kwargs: Any) -> Any:
    provider.critique_reply = CORRECT  # an examiner that MISSES the error (as in the captured run)
    provider.push(NO_TEMPLATE)
    provider.push(reply(lesson(name).model_dump()))
    return await orchestrator(container, max_revisions=0, **kwargs).run_solve(
        SolveInput(PROBLEM, ["number_theory"], None))


async def test_before_and_after_on_the_withheld_lesson(container: Container, provider: ScriptedProvider,
                                                       monkeypatch: pytest.MonkeyPatch) -> None:
    after = await _solve(container, provider, "effort_unspecified_withheld")
    assert after.acceptance.reason == "blocking_findings" and after.acceptance.unresolved == "both"
    assert any(f.startswith(modular_claims.DEFECT_MARKER) for f in after.acceptance.findings)
    assert after.best.status == "UNVERIFIED" and after.hints == []  # no status promotion, no hints
    assert after.acceptance.solution_digest == digest(after.best.solution) == after.acceptance.reviewed_digest
    sent = [str(r.messages[-1].content) for r in provider.requests if r.schema_name == "critique"]
    assert sent and "x^7 \\equiv x^{-1}" in sent[0]

    provider.requests.clear()
    monkeypatch.setattr(modular_claims, "defects", lambda analysis: [])  # the code before this change
    before = await _solve(container, provider, "effort_unspecified_withheld")
    assert before.acceptance.reason == "accepted"  # the captured failure: a false derivation shown as a lesson


async def test_the_accepted_lesson_stays_available_and_its_gap_awaits_live_validation(
        container: Container, provider: ScriptedProvider) -> None:
    outcome = await _solve(container, provider, "effort_medium_accepted")
    assert outcome.acceptance.reason == "accepted" and outcome.best.status == "UNVERIFIED"  # never "verified"
    sent = [str(r.messages[-1].content) for r in provider.requests if r.schema_name == "critique"]
    assert "không có lập luận chứng minh" in sent[0]  # what the examiner is now told; its reply is not testable here


SCRATCH_LESSON = steps_solution(
    "Với $x \\not\\equiv 0 \\pmod{7}$, ta có $x^{6} \\equiv 1 \\pmod{7}$.",
    "Kiểm tra lại: với mọi $x \\in \\{1, 2, \\dots, 6\\}$, ta có $x^{3} \\equiv x \\pmod{7}$.",
    "Vậy số dư là $1$.", answer="1")


async def test_an_edit_that_deletes_the_false_step_does_not_clear_the_defect(container: Container,
                                                                            provider: ScriptedProvider) -> None:
    """The copy editor may delete a scratch step ("Kiểm tra lại: …"); a deterministic refutation found on the text
    the examiner and the tools read is carried, as the examiner's findings are: an edit cannot repair mathematics."""
    assert defects_of(SCRATCH_LESSON)  # 2^3 = 8 ≡ 1, not 2 (mod 7)
    provider.edit_reply = edit([{"step": 2, "action": "delete"}])
    provider.critique_reply = CORRECT
    provider.push(NO_TEMPLATE)
    provider.push(reply(SCRATCH_LESSON.model_dump()))
    outcome = await orchestrator(container, max_revisions=0).run_solve(SolveInput(PROBLEM, ["number_theory"], None))
    best = outcome.best
    assert len(best.solution.parts[0].steps) == 2  # the scratch step was deleted
    assert defects_of(best.solution) == []  # nothing false remains in the shown text …
    assert outcome.acceptance.reason == "blocking_findings"  # … but the refutation is carried
    assert any(f.startswith(modular_claims.DEFECT_MARKER) for f in outcome.acceptance.findings)
    assert outcome.acceptance.solution_digest == digest(best.solution)  # decided on the edited text shown


async def test_a_refuted_lesson_is_not_a_lesson_anywhere(client: httpx.AsyncClient, container: Container,
                                                         provider: ScriptedProvider, auth: dict[str, str]) -> None:
    container.settings.solve_max_revisions = 0
    q = await confirmed_question(client, container, provider, auth)
    provider.critique_reply = CORRECT
    provider.push(NO_TEMPLATE)
    provider.push(reply(lesson("effort_unspecified_withheld").model_dump()))
    await client.post(f"/api/v1/questions/{q['id']}/solve", headers=auth, json={})
    await drain(container)
    url = f"/api/v1/questions/{q['id']}"
    view = (await client.get(f"{url}/solution", headers=auth)).json()
    assert view["acceptance"] == "withheld" and view["hints_total"] == 0 and view["solved"] is False
    shown = (await client.post(f"{url}/solution/reveal", headers=auth)).json()
    assert shown["parts"] == []
    assert (await client.post("/api/v1/sessions", headers=auth, json={"question_id": q["id"]})).status_code == 409


def test_the_marker_for_older_rows_matches_what_the_code_writes() -> None:
    (defect,) = defects_of(lesson("effort_unspecified_withheld"))
    assert modular_claims.DEFECT_MARKER in acceptance.DEFECT_MARKERS and defect.startswith(acceptance.DEFECT_MARKERS[2])
