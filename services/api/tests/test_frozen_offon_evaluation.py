"""The frozen OFF/ON examiner-comparison runner (scripts/frozen_offon_evaluation.py): schedule, cap guard, input
verification and the OFF arm. No provider."""

from __future__ import annotations

import ast
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

import scripts.frozen_offon_evaluation as offon
from app.agents.critic import critic_user
from app.diagnostics.spend_guard import SessionAllowanceExceeded
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims, modular_claims

from .test_equality_claims import solution

API = Path(__file__).resolve().parents[1]
KEYS = [f"item{i}" for i in range(11)]


def test_the_schedule_is_paired_counterbalanced_and_complete() -> None:
    plan = offon.schedule(KEYS)
    assert len(plan) == 44 <= offon.MAX_INVOCATIONS
    assert sorted((e["item"], e["arm"], e["rep"]) for e in plan) == sorted(
        (k, a, r) for k in KEYS for a in offon.ARMS for r in (1, 2))
    assert [e["rep"] for e in plan] == [1] * 22 + [2] * 22  # one full repetition before the second
    pairs = [plan[i:i + 2] for i in range(0, 44, 2)]
    assert all(p[0]["item"] == p[1]["item"] and {p[0]["arm"], p[1]["arm"]} == {"OFF", "ON"} for p in pairs)
    first1 = {p[0]["item"]: p[0]["arm"] for p in pairs[:11]}
    first2 = {p[0]["item"]: p[0]["arm"] for p in pairs[11:]}
    assert abs(sum(a == "OFF" for a in first1.values()) - sum(a == "ON" for a in first1.values())) <= 1
    assert all(first1[k] != first2[k] for k in KEYS)  # flipped in repetition 2
    assert offon.schedule(KEYS) == plan  # seeded, reproducible


def test_the_guard_counts_bounds_not_reservations_and_refuses_at_the_cap() -> None:
    guard = offon.BoundedCapGuard(Decimal("1.00"), Decimal("0.95"))
    guard.bound = Decimal("0.03")
    guard.before_reserve(Decimal("0.01"), purpose="critique", model="m")  # 0.95 + 0.03 ≤ 1.00
    guard.reserved(uuid.uuid4(), Decimal("0.01"))
    assert sum(guard.pending.values()) == Decimal("0.03")  # pending at its BOUND
    with pytest.raises(SessionAllowanceExceeded):  # 0.95 + 0.03 pending + 0.03 > 1.00
        guard.before_reserve(Decimal("0.01"), purpose="critique", model="m")
    with pytest.raises(SessionAllowanceExceeded):
        offon.BoundedCapGuard(Decimal("1.00"), Decimal(0)).before_reserve(Decimal("0.01"), purpose="solve", model="m")


def test_input_verification_rejects_any_difference_but_the_notes() -> None:
    sol = ModelSolution.model_validate(solution("Ta có $x + 1 = 1 + x$.").model_dump())
    note = "Bước 1: đẳng thức $1 = 2$ là SAI."
    off, on = critic_user("Tính.", sol, []), critic_user("Tính.", sol, [note])
    good = {"k": {"equality_notes": [note], "_user": {"OFF": off, "ON": on}}}
    assert offon.verify_inputs(good) == []
    tampered = {"k": {"equality_notes": [note], "_user": {"OFF": off, "ON": on + " Đáp án: 3."}}}
    assert offon.verify_inputs(tampered)
    leaked = {"k": {"equality_notes": [note], "_user": {"OFF": on, "ON": on}}}
    assert offon.verify_inputs(leaked)


async def test_the_off_arm_carries_no_equality_note_and_never_recomputes_one() -> None:
    problem = "Giải phương trình $x^2 - 5x + 6 = 0$."
    sol = solution("Ta có $x^2 - 5x + 6 = (x + 2)(x + 3)$.")
    claims = await modular_claims.analyse_bounded(sol)
    analysis = await equality_claims.analyse_bounded(problem, sol)
    assert equality_claims.examiner_notes(analysis)
    off = offon.arm_equalities("OFF", analysis)
    assert off.status == "complete" and off.checks == [] and equality_claims.examiner_notes(off) == []
    assert offon.notes_for("OFF", claims, analysis) == modular_claims.examiner_notes(claims)
    assert offon.notes_for("ON", claims, analysis)[-1] == equality_claims.examiner_notes(analysis)[-1]


def test_the_runner_never_reads_references_or_labels() -> None:
    tree = ast.parse((API / "scripts" / "frozen_offon_evaluation.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]  # the docstring may describe what is never read
    text = " ".join([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                    + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)])
    for word in ("references", "expected.json", "ground_truth", "reference_answer", "required_findings"):
        assert word not in text, word
