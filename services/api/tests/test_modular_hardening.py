"""Hardening of the finite-modular-claim checks (2026-11-30), offline.

1. Two reproduced input bugs, through the PUBLIC analysis path (`analyse`, `analyse_bounded`, `defects`,
   `examiner_notes`):
   - a range written with a zero step, `{1, 1, …, 3}`, raised ZeroDivisionError (it would have aborted a solve);
   - an explicitly written invalid modulus (`x ≡ 1 (mod 0)`) was treated as absent (`m or modulus`) and replaced by
     the claim's modulus, so the claim came back CONFIRMED over a domain the solution never stated.
2. Limits shared by congruence and permutation checks (points per claim, estimated work per claim and per solution).
3. Real execution deadlines: the whole analysis runs in a killable child process under one wall-clock deadline;
   completed refutations survive a timeout; cancellation and timeouts kill the child; the event loop stays free.
"""

from __future__ import annotations

import asyncio
import os
import time
from typing import Any

import pytest

from app.agents.orchestrator import SolveInput
from app.container import Container
from app.solvers.schemas import ModelSolution
from app.tools import modular, sandbox
from app.tools.modular import Domain, Unsupported, WorkLimit, check_congruence, check_permutation
from app.verification import modular_claims
from tests.conftest import ScriptedProvider
from tests.test_modular_claims import CORRECT, NO_TEMPLATE, PROBLEM, lesson, steps_solution
from tests.test_solving import orchestrator, reply


def checks(*steps: str) -> tuple[list[tuple[str, bool, str]], dict[str, int]]:
    analysis = modular_claims.analyse(steps_solution(*steps))
    return [(c.kind, c.explicit, c.outcome) for c in analysis.checks], analysis.unsupported


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# --- 1a. zero-step and malformed ranges ---------------------------------------------------------------------------

def test_a_zero_step_range_is_unsupported_not_a_crash() -> None:
    found, skipped = checks(r"Với mọi $x \in \{1, 1, \dots, 3\}$, ta có $x^{2} \equiv x^{2} \pmod{7}$.")
    assert found == [] and skipped == {"unreadable domain": 1}


@pytest.mark.parametrize("domain", [
    r"\{5, 4, \dots, 1\}",  # negative step
    r"\{1, 1, 1, \dots, 3\}",  # zero step, several terms
    r"\{1, 2, 4, \dots, 9\}",  # inconsistent terms
    r"\{1, 3, \dots, 8\}",  # end not on the step
    r"\{5, 6, \dots, 1\}",  # end before the written terms
    r"\{1, 2, \dots, 1234567890123456789012\}",  # too many digits
    r"\{a, b, \dots, c\}",
    r"\{1, 2, \dots\}",  # no end
    r"\{1, 1, 2\}",  # a list repeating an element
])
def test_malformed_ranges_are_never_read_as_some_other_domain(domain: str) -> None:
    found, skipped = checks(rf"Với mọi $x \in {domain}$, ta có $x^{{6}} \equiv 1 \pmod{{7}}$.")
    assert found == [] and skipped == {"unreadable domain": 1}


@pytest.mark.parametrize(("domain", "outcome"), [
    (r"\{1, 2, \dots, 6\}", "confirmed"),
    (r"\{1, 3, \dots, 5\}", "confirmed"),  # step 2
    (r"\{1, 2, 3, 4, 5, 6\}", "confirmed"),
    (r"\{0, 1, \dots, 6\}", "refuted"),  # 0^6 ≡ 0
])
def test_nearby_valid_ranges_still_work(domain: str, outcome: str) -> None:
    found, _ = checks(rf"Với mọi $x \in {domain}$, ta có $x^{{6}} \equiv 1 \pmod{{7}}$.")
    assert found == [("congruence", True, outcome)]


def test_a_zero_step_range_in_a_permutation_claim_or_a_restriction_is_unsupported() -> None:
    found, skipped = checks(r"Ánh xạ $x \mapsto x^{5} \pmod{7}$ là song ánh trên $\{1, 1, \dots, 6\}$.")
    assert found == [] and skipped == {"unsupported permutation claim": 1}
    # As an earlier restriction of an implicit claim: the intended domain is unknown, so the implicit claim is not
    # read (it is NOT checked over a wider domain than the solution wrote).
    found, skipped = checks(r"Xét $x \in \{1, 1, \dots, 6\}$.", r"Suy ra $x^{6} \equiv 1 \pmod{7}$.")
    assert found == [] and skipped.get("unreadable restriction") == 1


# --- 1b. invalid explicitly written moduli ------------------------------------------------------------------------

@pytest.mark.parametrize("modulus", ["0", "1", "00", "1000001", "123456789012345678901234567890"])
def test_an_invalid_case_modulus_is_never_replaced_by_the_claims(modulus: str) -> None:
    # Read with the claim's modulus 7 this would be CONFIRMED (1^2 ≡ 1): the captured bug.
    found, skipped = checks(rf"Với $x \equiv 1 \pmod{{{modulus}}}$, ta có $x^{{2}} \equiv 1 \pmod{{7}}$.")
    assert found == [] and skipped.get("invalid modulus", 0) >= 1


def test_an_invalid_modulus_is_refused_in_every_position() -> None:
    cases = [
        r"Với $x \not\equiv 0 \pmod{0}$, ta có $x^{6} \equiv 1 \pmod{7}$.",  # a ≢ restriction
        r"Ta có $3^{2} \equiv 2 \pmod{0}$.",  # the claim's own modulus (numeric)
        r"Với mọi $x \in \{1, 2, \dots, 6\}$, ta có $x^{6} \equiv 1 \pmod{1}$.",
        r"Ánh xạ $x \mapsto x^{5} \pmod{0}$ là song ánh trên $\{1, 2, \dots, 6\}$, vì $f(x) \equiv x^{5} \pmod{7}$.",
        r"Ánh xạ $x \mapsto x^{5}$ là song ánh trên $\mathbb{Z}_{0}^{*}$.",
    ]
    for step in cases:
        found, skipped = checks(step)
        assert found == [], step
        assert {"invalid modulus", "unsupported permutation claim"} & set(skipped), (step, skipped)
        assert not any(k.startswith("checker error") for k in skipped), (step, skipped)
    # Two different VALID moduli in one permutation claim: ambiguous, skipped (no silent choice).
    found, skipped = checks(r"Ánh xạ $x \mapsto x^{5} \pmod{11}$ là song ánh trên $\{1, 2, \dots, 6\}$, "
                            r"vì $f(x) \equiv x^{5} \pmod{7}$.")
    assert found == [] and skipped.get("several moduli") == 1


def test_an_invalid_restriction_stops_the_implicit_reading_instead_of_widening_it() -> None:
    found, skipped = checks(r"Với $x \not\equiv 0 \pmod{0}$.", r"Suy ra $x^{7} \equiv x^{-1} \pmod{107}$.")
    assert found == [] and skipped.get("unreadable restriction") == 1


def test_restrictions_from_different_cases_leave_the_implicit_claim_unread() -> None:
    found, skipped = checks(r"Với $x \not\equiv 1 \pmod{107}$, ta có $x - 1 \not\equiv 0 \pmod{107}$.",
                            r"Với $x \equiv 1 \pmod{107}$ thì $P(x) = 7$.",
                            r"Do đó $\frac{x^7 - 1}{x - 1} \equiv 1 + x \pmod{107}$.")
    assert found == [] and skipped.get("contradictory restrictions") == 1


def test_valid_and_missing_moduli_keep_their_meaning() -> None:
    # A valid case modulus (a divisor of the claim's): checked on that class.
    assert checks(r"Với $n \equiv 1 \pmod{3}$, ta có $n^{2} \equiv 1 \pmod{9}$.")[0] == [
        ("congruence", True, "refuted")]  # n = 4: 16 ≡ 7 (mod 9)
    assert checks(r"Với $n \equiv 1 \pmod{3}$, ta có $n^{3} \equiv 1 \pmod{9}$.")[0] == [
        ("congruence", True, "confirmed")]
    # A case condition with NO modulus written: the claim's modulus, as before.
    assert checks(r"Với $x \equiv 2$, ta có $x^{3} \equiv 1 \pmod{7}$.")[0] == [("congruence", True, "confirmed")]
    # Leading zeros are the same valid number.
    assert checks(r"Ta có $2^{3} \equiv 1 \pmod{007}$.")[0] == [("congruence", True, "confirmed")]
    # A ≢ restriction without its own modulus uses the claim's (written once): unchanged.
    assert checks(r"Với $x \not\equiv 0$, ta có $x^{6} \equiv 1 \pmod{7}$.")[0] == [("congruence", True, "confirmed")]


def test_no_input_bug_reaches_the_defects_or_the_notes() -> None:
    solution = steps_solution(r"Với mọi $x \in \{1, 1, \dots, 3\}$, ta có $x \equiv 2 \pmod{5}$.",
                              r"Với $x \equiv 1 \pmod{0}$, ta có $x^{2} \equiv 1 \pmod{7}$.")
    analysis = modular_claims.analyse(solution)
    assert modular_claims.defects(analysis) == [] and modular_claims.examiner_notes(analysis) == []
    assert analysis.status == "complete" and not any(k.startswith("checker error") for k in analysis.unsupported)


# --- 2. limits, the same for congruences and permutations ---------------------------------------------------------

POLY = " + ".join(f"{k} \\cdot x^{{{k}}}" for k in range(1, 40))  # ≈400 nodes on both sides
POLY_ASCII = "+".join(f"{k}*x^{k}" for k in range(1, 40))


def heavy(n: int, modulus: int = 10_007) -> str:
    return rf"Với mọi $x \in \{{1, 2, \dots, {n}\}}$, ta có ${POLY} \equiv {POLY} \pmod{{{modulus}}}$."


def test_claim_limits_are_the_same_for_congruences_and_permutations() -> None:
    big = Domain.interval(1, 50_000)
    with pytest.raises(WorkLimit):
        check_congruence(POLY_ASCII, POLY_ASCII, "x", 100_003, big)
    with pytest.raises(WorkLimit):
        check_permutation(POLY_ASCII, "x", 100_003, Domain.interval(1, 50_000))
    with pytest.raises(Unsupported):
        Domain(tuple(range(modular.MAX_DOMAIN + 1)), "too many")  # explicit lists too, not only ranges
    with pytest.raises(Unsupported):
        modular_claims._case_domain("x", 1, 3, 999_999)  # enumerating would exceed the domain cap
    small = check_congruence("x^7", "x^(-1)", "x", 107, Domain.residues(107, exclude=[0]))
    assert 0 < small.work < 10_000 and check_permutation("x^7", "x", 107, Domain.residues(107, units=True)).work


def test_the_solution_work_budget_skips_claims_instead_of_stalling() -> None:
    steps = [heavy(2000) for _ in range(4)]  # 2000 × 466 nodes ≈ 932 000 each: three fit in 3 000 000, not four
    started = time.monotonic()
    analysis = modular_claims.analyse(steps_solution(*steps))
    assert len(analysis.checks) == 3 and analysis.unsupported == {"work limit": 1}
    assert analysis.work_used <= modular_claims.MAX_SOLUTION_WORK
    assert time.monotonic() - started < 10  # ≈1.1 s on the dev machine


# --- 3. deadlines ---------------------------------------------------------------------------------------------------

REFUTED_FIRST = r"Với mọi $x \in \{1, 2, \dots, 6\}$, ta có $x^{3} \equiv x \pmod{7}$."  # 2^3 = 8 ≡ 1, not 2


@pytest.fixture
async def warm() -> None:
    """Start the forkserver before timing anything (a cold start is part of the deadline in the app, too)."""
    assert (await modular_claims.analyse_bounded(steps_solution("Ta có $1 \\equiv 1 \\pmod{2}$."))).status == \
        "complete"


@pytest.fixture
def target(monkeypatch: pytest.MonkeyPatch) -> Any:
    def use(name: str) -> None:
        monkeypatch.setitem(sandbox.STREAMS, "modular_analysis", f"tests.modular_slow_targets:{name}")
    return use


async def test_bounded_analysis_equals_the_in_process_one_on_the_captured_lessons(warm: None) -> None:
    for name in ("effort_unspecified_withheld", "effort_medium_accepted", "temperature_02_withheld",
                 "temperature_06_withheld"):
        local = modular_claims.analyse(lesson(name))
        bounded = await modular_claims.analyse_bounded(lesson(name))
        assert bounded.status == "complete" and bounded.seconds is not None and bounded.seconds < 4
        assert bounded.checks == local.checks and bounded.unsupported == local.unsupported, name
        assert modular_claims.defects(bounded) == modular_claims.defects(local)
        assert modular_claims.examiner_notes(bounded) == modular_claims.examiner_notes(local)


async def test_a_real_slow_analysis_times_out_and_keeps_the_completed_refutation(warm: None) -> None:
    solution = steps_solution(REFUTED_FIRST, heavy(2000), heavy(2000), heavy(2000))
    ticks: list[float] = []

    async def ticker() -> None:
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.01)
            now = time.monotonic()
            ticks.append(now - last)
            last = now

    beat = asyncio.create_task(ticker())
    started = time.monotonic()
    analysis = await modular_claims.analyse_bounded(solution, deadline_seconds=0.4)
    elapsed = time.monotonic() - started
    beat.cancel()
    assert analysis.status == "timeout" and elapsed < 0.4 + 0.5
    assert [c.outcome for c in analysis.checks][:1] == ["refuted"]
    assert len(analysis.checks) < 4  # stopped before the end
    (defect,) = modular_claims.defects(analysis)  # the genuine refutation still blocks
    assert defect.startswith(modular_claims.DEFECT_MARKER)
    notes = modular_claims.examiner_notes(analysis)
    assert "CHƯA được kiểm tra" in notes[-1]  # silence after a timeout is not "nothing false"
    assert all(not c.outcome == "confirmed" or c.step in (2, 3) for c in analysis.checks)  # only completed ones
    assert max(ticks) < 0.15  # the event loop kept running while the child computed
    assert sandbox._running == set()


async def test_a_runaway_checker_is_killed_at_the_deadline(warm: None, target: Any) -> None:
    target("refute_then_spin")
    outcome = await sandbox.run_stream("modular_analysis", {"solution": steps_solution(REFUTED_FIRST).model_dump(
        mode="json")}, 0.5)
    assert outcome.status == "timeout" and outcome.pid is not None and outcome.seconds < 1.0
    assert not _alive(outcome.pid) and sandbox._running == set()
    analysis = await modular_claims.analyse_bounded(steps_solution(REFUTED_FIRST), deadline_seconds=0.5)
    assert analysis.status == "timeout" and modular_claims.defects(analysis)  # refutation kept, then killed


async def test_cancelling_the_caller_kills_the_child_promptly(warm: None, target: Any) -> None:
    target("spin")
    task = asyncio.create_task(modular_claims.analyse_bounded(steps_solution(REFUTED_FIRST), deadline_seconds=60))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if sandbox._running:
            break
    (pid,) = sandbox._running
    assert _alive(pid)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(100):  # the worker thread polls every 50 ms
        if not _alive(pid):
            break
        await asyncio.sleep(0.01)
    assert not _alive(pid) and sandbox._running == set()


async def test_run_check_cancellation_also_kills_its_child(warm: None) -> None:
    payload = {"ranges": {v: [1, 37] for v in "abcd"}, "conditions": ["binomial(a*b*c, d) > 0"], "count": 1}
    task = asyncio.create_task(sandbox.run_check("count", payload, limit_seconds=60))
    for _ in range(200):
        await asyncio.sleep(0.01)
        if sandbox._running:
            break
    (pid,) = sandbox._running
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for _ in range(100):
        if not _alive(pid):
            break
        await asyncio.sleep(0.01)
    assert not _alive(pid) and sandbox._running == set()


async def test_a_crashing_checker_or_malformed_payload_is_an_error_never_a_confirmation(warm: None,
                                                                                         target: Any) -> None:
    target("crash")
    analysis = await modular_claims.analyse_bounded(steps_solution(REFUTED_FIRST))
    assert analysis.status == "error" and "ZeroDivisionError" in analysis.detail and analysis.checks == []
    assert modular_claims.defects(analysis) == []
    assert modular_claims.examiner_notes(analysis) == [modular_claims.INCOMPLETE_NOTE.format(why="lỗi của công cụ")]
    outcome = await sandbox.run_stream("modular_analysis", {"solution": {"parts": "not a solution"}}, 2)
    assert outcome.status == "error"


async def test_the_wait_for_a_free_slot_counts_against_the_deadline(warm: None) -> None:
    held = [sandbox._slots.acquire(timeout=1) for _ in range(2)]
    try:
        started = time.monotonic()
        analysis = await modular_claims.analyse_bounded(steps_solution(REFUTED_FIRST), deadline_seconds=0.3)
        assert analysis.status == "timeout" and "slot" in analysis.detail and time.monotonic() - started < 0.8
    finally:
        for ok in held:
            if ok:
                sandbox._slots.release()


# --- 4. the pipeline ----------------------------------------------------------------------------------------------

async def test_the_analysis_runs_once_per_attempt_and_feeds_both_defects_and_notes(
        container: Container, provider: ScriptedProvider, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    real = modular_claims.analyse_bounded

    async def counted(solution: ModelSolution, deadline_seconds: float | None = None) -> modular_claims.Analysis:
        calls.append(solution.parts[0].steps[0][:20])
        return await real(solution, deadline_seconds)

    monkeypatch.setattr(modular_claims, "analyse_bounded", counted)
    provider.critique_reply = CORRECT
    provider.push(NO_TEMPLATE)
    provider.push(reply(lesson("effort_unspecified_withheld").model_dump()))
    outcome = await orchestrator(container, max_revisions=0).run_solve(SolveInput(PROBLEM, ["number_theory"], None))
    assert len(calls) == 1  # not again for the examiner (nor for its second try)
    assert outcome.acceptance.reason == "blocking_findings"
    sent = [str(r.messages[-1].content) for r in provider.requests if r.schema_name == "critique"]
    assert sent and "x^7 \\equiv x^{-1}" in sent[0]


async def test_a_timeout_in_the_pipeline_keeps_the_refutation_and_never_promotes(
        container: Container, provider: ScriptedProvider, target: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    target("refute_then_spin")
    monkeypatch.setattr(modular_claims, "DEADLINE_SECONDS", 0.5)
    provider.critique_reply = CORRECT  # an examiner that misses everything
    provider.push(NO_TEMPLATE)
    provider.push(reply(steps_solution(REFUTED_FIRST, "Vậy số dư là $1$.", answer="1").model_dump()))
    outcome = await orchestrator(container, max_revisions=0).run_solve(SolveInput(PROBLEM, ["number_theory"], None))
    assert outcome.acceptance.reason == "blocking_findings"
    assert any(f.startswith(modular_claims.DEFECT_MARKER) for f in outcome.acceptance.findings)
    assert outcome.best.status == "UNVERIFIED" and outcome.hints == []
    sent = [str(r.messages[-1].content) for r in provider.requests if r.schema_name == "critique"]
    assert "CHƯA được kiểm tra" in sent[0]


async def test_a_timeout_with_nothing_completed_blocks_nothing_and_confirms_nothing(
        container: Container, provider: ScriptedProvider, target: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """The accepted lesson with a checker that never finishes: the outcome is what it was before the checker existed
    (the examiner decides), the examiner is told the check did not finish, and no status is raised."""
    target("spin")
    monkeypatch.setattr(modular_claims, "DEADLINE_SECONDS", 0.3)
    provider.critique_reply = CORRECT
    provider.push(NO_TEMPLATE)
    provider.push(reply(lesson("effort_medium_accepted").model_dump()))
    outcome = await orchestrator(container, max_revisions=0).run_solve(SolveInput(PROBLEM, ["number_theory"], None))
    assert outcome.best.status == "UNVERIFIED" and outcome.best.defects == []
    sent = [str(r.messages[-1].content) for r in provider.requests if r.schema_name == "critique"]
    assert "CHƯA được kiểm tra" in sent[0] and "không có lập luận chứng minh" not in sent[0]
