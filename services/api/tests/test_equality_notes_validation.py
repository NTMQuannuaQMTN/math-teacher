"""Offline checks for the equality-notes validation (OFF vs ON, rubric A). Nothing here reaches a provider."""

from __future__ import annotations

import ast
import hashlib
import json
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents import critic
from app.agents.critic import CRITIC_SYSTEM, Critique, critic_user, critique_solution
from app.diagnostics import spend_guard
from app.diagnostics.spend_guard import SessionAllowanceExceeded
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims, modular_claims
from scripts import equality_notes_validation as val

API = Path(__file__).resolve().parents[1]
RECORDS = API / "tests" / "fixtures" / "evaluation" / "equality_notes_2026_11_30"  # see PROVENANCE.json


def solution(*steps: str) -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Tính.", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": "Vậy kết quả là $1$.",
                   "machine_answer": {"solutions": None, "value": "1", "point": None}, "steps": list(steps)}]})


class CapturingGateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def structured(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return SimpleNamespace(value=Critique(verdict="correct", issues=[], confidence=0.9), cost_sgd=Decimal("0.001"))


BOTH = solution("Với mọi $x \\in \\{1, 2\\}$, ta có $x^2 \\equiv 2 \\pmod{3}$.", "Ta có $49 - 32 = 18$.")


async def _send(arm: str, sol: ModelSolution, problem: str = "Tính.") -> tuple[dict[str, Any], list[str], list[str]]:
    claims = await modular_claims.analyse_bounded(sol)
    equalities = await equality_claims.analyse_bounded(problem, sol)
    gateway = CapturingGateway()
    await critique_solution(gateway, CallContext("critique", None, None), problem, sol,  # type: ignore[arg-type]
                            claims=claims, equalities=val.arm_equalities(arm, equalities))
    return gateway.calls[0], modular_claims.examiner_notes(claims), equality_claims.examiner_notes(equalities)


# --- 1. the two arms differ only by the equality notes ---------------------------------------------------------------

async def test_off_and_on_differ_only_by_the_appended_equality_notes() -> None:
    off, modular_notes, equality_notes = await _send("OFF", BOTH)
    on, _, _ = await _send("ON", BOTH)
    assert modular_notes and equality_notes  # this lesson has both kinds
    assert off["messages"][0].content == on["messages"][0].content == CRITIC_SYSTEM  # rubric A in both
    same = ("tier", "output", "max_tokens", "schema_name", "temperature", "thinking", "timeout_seconds", "max_retries")
    assert {k: off[k] for k in same} == {k: on[k] for k in same}
    assert off["messages"][1].content == critic_user("Tính.", BOTH, modular_notes)
    assert on["messages"][1].content == critic_user("Tính.", BOTH, modular_notes + equality_notes)
    assert all(n in on["messages"][1].content for n in modular_notes)  # no modular note is lost in ON
    assert not any(n in off["messages"][1].content for n in equality_notes)
    assert val.arm_notes("ON", await modular_claims.analyse_bounded(BOTH),
                         await equality_claims.analyse_bounded("Tính.", BOTH)) == modular_notes + equality_notes


async def test_without_equality_notes_the_two_requests_are_identical() -> None:
    clean = solution("Ta có $x + 1 = 1 + x$ và $49 - 32 = 17$.")
    off, _, notes = await _send("OFF", clean)
    on, _, _ = await _send("ON", clean)
    assert notes == [] and off["messages"][1].content == on["messages"][1].content


def test_the_runner_never_passes_a_rubric_and_off_is_an_empty_complete_analysis() -> None:
    source = (API / "scripts" / "equality_notes_validation.py").read_text(encoding="utf-8")
    calls = [n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)]
    assert not any(k.arg == "system" for c in calls for k in c.keywords)
    assert "critic_candidates" not in source
    empty = val.arm_equalities("OFF", equality_claims.analyse("Tính.", BOTH))
    assert empty.status == "complete" and empty.checks == [] and equality_claims.examiner_notes(empty) == []


# --- 2. the frozen inputs ---------------------------------------------------------------------------------------------

def _frozen() -> tuple[str, str, str, str]:
    lessons = (RECORDS / "lessons.json").read_text(encoding="utf-8")
    plan = (RECORDS / "plan.json").read_text(encoding="utf-8")
    return lessons, hashlib.sha256(lessons.encode()).hexdigest(), plan, hashlib.sha256(plan.encode()).hexdigest()


def _as_frozen_checker(monkeypatch: pytest.MonkeyPatch) -> None:
    """The 2026-11-30 run used the checker frozen at EQUALITY_SOURCE_SHA256; the checker has since changed (the
    2026-12-01 problem-context fix), so the runner's own mechanics are tested as if it were still that code."""
    monkeypatch.setattr(val, "equality_source_sha256", lambda: val.EQUALITY_SOURCE_SHA256)


def test_the_finished_run_refuses_the_changed_checker() -> None:
    lessons, ls, plan, ps = _frozen()
    assert val.equality_source_sha256() != val.EQUALITY_SOURCE_SHA256
    assert val.check_frozen(lessons, ls, plan, ps) == ["equality checker differs from the frozen code"]


def test_the_frozen_inputs_pass_and_any_change_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    _as_frozen_checker(monkeypatch)
    lessons, ls, plan, ps = _frozen()
    assert val.check_frozen(lessons, ls, plan, ps) == []
    assert val.check_frozen(lessons + " ", ls, plan, ps) == ["lesson set hash is not the frozen one"]
    tampered = json.loads(lessons)
    tampered["lessons"][0]["expected"] = "has_issues"
    raw = json.dumps(tampered)
    raw_sha = hashlib.sha256(raw.encode()).hexdigest()
    assert any("unexpected fields" in p for p in val.check_frozen(raw, raw_sha, plan, ps))
    for change in ({"max_requests": 41}, {"cap_sgd": "0.25"}):
        looser = {**json.loads(plan), **change}
        raw_plan = json.dumps(looser)
        assert "plan limits differ from the runner's" in val.check_frozen(
            lessons, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest())
    other_arm = json.loads(plan)
    other_arm["order"][0]["arm"] = "B"
    raw_plan = json.dumps(other_arm)
    assert "plan does not match the lesson set or uses another arm" in val.check_frozen(
        lessons, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest())
    monkeypatch.setattr(val, "equality_source_sha256", lambda: "0" * 64)
    assert "equality checker differs from the frozen code" in val.check_frozen(lessons, ls, plan, ps)
    monkeypatch.setattr(val, "CRITIC_SYSTEM", CRITIC_SYSTEM + " ")
    assert "rubric A differs from the frozen text" in val.check_frozen(lessons, ls, plan, ps)


def test_the_plan_is_counterbalanced_and_within_the_limits() -> None:
    _, ls, plan_raw, _ = _frozen()
    plan = json.loads(plan_raw)
    assert plan["lessons_sha256"] == ls and plan["cap_sgd"] == "0.15" and plan["max_requests"] == 40
    order = plan["order"]
    assert [e["seq"] for e in order] == list(range(1, 33))
    assert all(e["rep"] == 1 for e in order[:16])  # one complete pair per lesson comes first
    by_lesson: dict[str, list[dict[str, Any]]] = {}
    for e in order:
        by_lesson.setdefault(e["lesson"], []).append(e)
    assert len(by_lesson) == 8
    for entries in by_lesson.values():
        assert sorted((e["arm"], e["rep"]) for e in entries) == [("OFF", 1), ("OFF", 2), ("ON", 1), ("ON", 2)]
        firsts = [min((e for e in entries if e["rep"] == rep), key=lambda e: e["seq"])["arm"] for rep in (1, 2)]
        assert sorted(firsts) == ["OFF", "ON"]


def test_labels_and_references_cannot_reach_the_examiner() -> None:
    lessons_raw, *_ = _frozen()
    tree = ast.parse((API / "scripts" / "equality_notes_validation.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]
    code_text = " ".join([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                         + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
                         + [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)])
    for word in ("expected", "manifest", "ground_truth", "reference", "build_lessons"):
        assert word not in code_text.replace("unexpected", ""), word
    expected = json.loads((RECORDS / "expected.json").read_text(encoding="utf-8"))
    for lesson in json.loads(lessons_raw)["lessons"]:
        assert set(lesson) == val.LESSON_FIELDS
        prompt = critic_user(lesson["problem_text"], ModelSolution.model_validate(lesson["solution"]), [])
        review = expected["lessons"][lesson["key"]]
        assert review["required"] is None or review["required"][:30] not in prompt
        assert review["final_answer"] not in prompt


# --- 3. the runner's guard and stopping -------------------------------------------------------------------------------

def _fake_container(monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.examiner_live_validation as live

    async def no_ledger(container: Any) -> dict[str, Any]:
        return {}

    async def aclose() -> None:
        return None

    async def status() -> Any:
        return SimpleNamespace(spent_sgd=Decimal("0.2"), reserved_sgd=Decimal(0))

    monkeypatch.setattr(live, "preflight", lambda settings: [])
    monkeypatch.setattr(live, "ledger", no_ledger)
    monkeypatch.setattr(val, "build_container", lambda settings: SimpleNamespace(
        gateway=object(), aclose=aclose, budget=SimpleNamespace(status=status)))


async def test_the_runner_stops_at_the_request_limit_and_passes_the_arms_correctly(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _as_frozen_checker(monkeypatch)
    lessons_raw, ls, plan_raw, _ = _frozen()
    plan = json.loads(plan_raw)
    plan["max_requests"] = 3
    # The checker's notes have changed since the 2026-11-30 run (conditional wording, 2026-12-01), so the real frozen
    # plan is refused (tested below); the runner's MECHANICS are tested with a plan frozen on today's inputs.
    lessons = {lesson["key"]: lesson for lesson in json.loads(lessons_raw)["lessons"]}
    _, records = await val.precompute(lessons)
    plan["inputs"] = {k: r["user_sha256"] for k, r in records.items()}
    raw_plan = json.dumps(plan)
    monkeypatch.setattr(val, "MAX_REQUESTS", 3)
    _fake_container(monkeypatch)
    seen: list[tuple[str, int, list[str]]] = []

    async def fake_critique(gateway: Any, ctx: CallContext, problem: str, sol: ModelSolution, *,
                            claims: modular_claims.Analysis, equalities: equality_claims.Analysis) -> Any:
        assert ctx.purpose == "critique" and isinstance(gateway, val.RecordingGateway)
        try:
            spend_guard.before_reserve(Decimal("0.01"), purpose=ctx.purpose, model="m")
        except SessionAllowanceExceeded:
            return None
        seen.append((problem[:12], id(claims), equality_claims.examiner_notes(equalities)))
        return critic.CritiqueResult(Critique(verdict="correct", issues=[], confidence=0.9), Decimal("0.001"))

    monkeypatch.setattr(val, "critique_solution", fake_critique)
    out = tmp_path / "results.json"
    assert await val.run(lessons_raw, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest(), out, False) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    rows = report["judgements"]
    assert len(seen) == 3 and len(rows) == 32
    assert rows[3]["examiner"] == "refused by the session guard"
    assert all(r["examiner"].startswith("not_run") for r in rows[4:])
    assert report["guard"]["requests_allowed"] == 3 and report["guard"]["prior_sgd"] == "0"
    # seq 1-2: F4 ON then OFF (no equality notes either way); seq 3: A1 OFF gets no equality note
    assert [e["arm"] for e in plan["order"][:3]] == ["ON", "OFF", "OFF"]
    assert seen[0][1] == seen[1][1] and seen[2][2] == []
    # (2026-12-01) A1's conditional Vi-ét findings are withheld since its roots are unread, so A1's arms are now
    # identical; F2's certain arithmetic notes still make its arms differ
    assert report["analyses"]["A1"]["equality_notes"] == [] and report["analyses"]["A1"]["arms_identical"]
    assert report["analyses"]["F2"]["equality_notes"] and not report["analyses"]["F2"]["arms_identical"]
    assert report["analyses"]["F4"]["arms_identical"]


async def test_the_runner_refuses_when_inputs_differ_from_the_frozen_ones(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lessons_raw, ls, plan_raw, _ = _frozen()
    plan = json.loads(plan_raw)
    plan["inputs"]["A1"]["ON"] = "0" * 64
    raw_plan = json.dumps(plan)
    _fake_container(monkeypatch)
    monkeypatch.setattr(val, "critique_solution", lambda *a, **k: pytest.fail("must not call the examiner"))
    out = tmp_path / "o.json"
    assert await val.run(lessons_raw, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest(), out, False) == 3
    assert not out.exists()


async def test_the_runner_refuses_before_anything_when_isolation_fails(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.examiner_live_validation as live
    lessons_raw, ls, plan_raw, ps = _frozen()
    monkeypatch.setattr(live, "preflight", lambda settings: ["database is not the isolated one"])
    monkeypatch.setattr(val, "build_container", lambda settings: pytest.fail("must not build a container"))
    assert await val.run(lessons_raw, ls, plan_raw, ps, tmp_path / "o.json", False) == 3
    assert not (tmp_path / "o.json").exists()


def test_the_guard_refuses_other_purposes_and_counts_pending_reservations_in_full() -> None:
    from scripts.examiner_live_validation import ExaminerOnlyGuard
    guard = ExaminerOnlyGuard(Decimal("0.15"), Decimal(0), 40)
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    guard.before_reserve(Decimal("0.10"), purpose="critique", model="m")
    guard.reserved(uuid.uuid4(), Decimal("0.10"))  # the gateway records the reservation: pending, not yet settled
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.06"), purpose="critique", model="m")  # 0.10 pending + 0.06 > 0.15
    assert guard.requests == 1 and len(guard.refused) == 2
