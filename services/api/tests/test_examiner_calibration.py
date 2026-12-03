"""Offline checks for the examiner calibration (baseline A vs candidate B). Nothing here reaches a provider."""

from __future__ import annotations

import ast
import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from app.agents import critic
from app.agents.critic import CRITIC_SYSTEM, Critique, critic_user, critique_solution
from app.agents.critic_candidates import CRITIC_SYSTEM_B, RUBRIC_B_EDITS, RUBRICS, rubric_sha256
from app.diagnostics import spend_guard
from app.diagnostics.spend_guard import SessionAllowanceExceeded
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution
from app.verification import modular_claims
from scripts import examiner_calibration as cal

API = Path(__file__).resolve().parents[1]
RECORDS = API / "tests" / "fixtures" / "evaluation" / "examiner_calibration_2026_11_30"  # see PROVENANCE.json
BASELINE_A_SHA256 = "bf7f17d93afca61bf1f407c26f6b059bd4a4d0135f2579b8764972e78f37a058"  # CRITIC_SYSTEM at the start
FROZEN_B_SHA256 = "9b986623075d33955e1ea807a7fad5b0b7bbcebc5c4727b6a1a67f7aad2ad7d4"


def _solution(steps: list[str], final: str = "Vậy $x = 1$.") -> ModelSolution:
    return ModelSolution.model_validate({
        "solved": True, "unsolved_reason_vi": None, "approach_vi": "Biến đổi.", "techniques": [],
        "parts": [{"label": "", "answer_kind": "value", "final_answer_latex": final,
                   "machine_answer": {"solutions": None, "value": "1", "point": None}, "steps": steps}]})


class CapturingGateway:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    async def structured(self, **kwargs: Any) -> Any:
        spend_guard.before_reserve(Decimal("0.01"), purpose=kwargs["ctx"].purpose, model="m")
        self.calls.append(kwargs)
        return SimpleNamespace(value=Critique(verdict="correct", issues=[], confidence=0.9), cost_sgd=Decimal("0.001"))


# --- 1. the rubric texts --------------------------------------------------------------------------------------

def test_baseline_a_is_the_unchanged_app_rubric() -> None:
    assert RUBRICS["A"] is CRITIC_SYSTEM
    assert rubric_sha256("A") == BASELINE_A_SHA256  # byte-identical to the rubric at the start of this task


def test_candidate_b_differs_from_a_only_by_the_listed_edits() -> None:
    assert rubric_sha256("B") == FROZEN_B_SHA256  # frozen before any live call
    rebuilt = CRITIC_SYSTEM
    for old, new in RUBRIC_B_EDITS:
        assert CRITIC_SYSTEM.count(old) == 1 and new != old
        rebuilt = rebuilt.replace(old, new)
    assert rebuilt == CRITIC_SYSTEM_B
    undone = CRITIC_SYSTEM_B
    for old, new in reversed(RUBRIC_B_EDITS):
        assert undone.count(new) == 1
        undone = undone.replace(new, old)
    assert undone == CRITIC_SYSTEM  # nothing else changed
    # each edit keeps its anchor text (an insertion or a narrow rewording, not a removal of a rule)
    assert all(new.startswith(old.split(")")[0]) or new.startswith(old.rstrip(";")) for old, new in RUBRIC_B_EDITS)


def test_candidate_b_keeps_the_output_contract_and_the_existing_rules() -> None:
    for sentence in ('Reply with a single JSON object.', 'verdict = "correct" only when there is no error and no gap.',
                     "A pivotal lemma that a marker expects to see proved", "Tool notes, when present",
                     'Report as "error"', 'Report as "presentation"', "do not solve the problem again"):
        assert sentence in CRITIC_SYSTEM and sentence in CRITIC_SYSTEM_B
    # the citation rule names the curriculum-allowed theorems and the two the official key cites, and still demands
    # hypotheses and application checks; it never covers a non-standard claim or the question's own result
    assert "check instead that its hypotheses" in CRITIC_SYSTEM_B and "Fermat nhỏ, Wilson" in CRITIC_SYSTEM_B
    assert "nor the result the question asks to establish" in CRITIC_SYSTEM_B
    assert "Fermat" not in CRITIC_SYSTEM  # baseline untouched


# --- 2. production keeps rubric A ----------------------------------------------------------------------------

def test_no_app_module_uses_the_candidate() -> None:
    users = [p for p in (API / "app").rglob("*.py")
             if p.name != "critic_candidates.py" and "critic_candidates" in p.read_text(encoding="utf-8")]
    assert users == []
    source = (API / "app" / "agents" / "orchestrator.py").read_text(encoding="utf-8")
    assert "system=" not in "".join(re.findall(r"critique_solution\([^)]*\)", source, flags=re.S))


async def test_the_default_examiner_call_sends_rubric_a() -> None:
    gateway = CapturingGateway()
    solution = _solution(["$x = 1$."])
    await critique_solution(gateway, CallContext("critique", None, None), "Tìm $x$.", solution)  # type: ignore[arg-type]
    assert gateway.calls[0]["messages"][0].content == CRITIC_SYSTEM


async def test_a_and_b_requests_differ_only_in_the_system_text() -> None:
    solution = _solution(["Vì $x \\equiv 2 \\pmod{3}$ nên $x^2 \\equiv 1 \\pmod{3}$."])
    claims = await modular_claims.analyse_bounded(solution)
    sent = {}
    for name in ("A", "B"):
        gateway = CapturingGateway()
        await critique_solution(gateway, CallContext("critique", None, None), "Đề.", solution,  # type: ignore[arg-type]
                                claims=claims, system=RUBRICS[name])
        sent[name] = gateway.calls[0]
    a, b = sent["A"], sent["B"]
    assert a["messages"][0].content == CRITIC_SYSTEM and b["messages"][0].content == CRITIC_SYSTEM_B
    assert a["messages"][1].content == b["messages"][1].content  # same problem, solution and tool notes
    same = ("tier", "output", "max_tokens", "schema_name", "temperature", "thinking", "timeout_seconds", "max_retries")
    assert {k: a[k] for k in same} == {k: b[k] for k in same}
    assert (a["tier"], a["max_tokens"], a["temperature"], a["thinking"], a["max_retries"]) == \
        ("reasoning", 4000, 0.0, False, 0)


# --- 3. the frozen inputs ---------------------------------------------------------------------------------------

def _frozen() -> tuple[str, str, str, str]:
    lessons = (RECORDS / "lessons.json").read_text(encoding="utf-8")
    plan = (RECORDS / "plan.json").read_text(encoding="utf-8")
    return lessons, hashlib.sha256(lessons.encode()).hexdigest(), plan, hashlib.sha256(plan.encode()).hexdigest()


def test_the_frozen_lessons_and_plan_pass_and_any_change_is_refused() -> None:
    lessons, ls, plan, ps = _frozen()
    assert cal.check_frozen(lessons, ls, plan, ps) == []
    assert cal.check_frozen(lessons + " ", ls, plan, ps) == ["lesson set hash is not the frozen one"]
    tampered = json.loads(lessons)
    tampered["lessons"][0]["reference_answer"] = "57/4"
    raw = json.dumps(tampered)
    assert any("unexpected fields" in p for p in cal.check_frozen(raw, hashlib.sha256(raw.encode()).hexdigest(),
                                                                  plan, ps))
    looser = json.loads(plan)
    looser["max_requests"] = 41
    raw_plan = json.dumps(looser)
    assert "plan limits differ from the runner's" in cal.check_frozen(
        lessons, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest())


def test_the_plan_is_counterbalanced_and_within_the_limits() -> None:
    _, ls, plan_raw, _ = _frozen()
    plan = json.loads(plan_raw)
    assert plan["lessons_sha256"] == ls and plan["cap_sgd"] == "0.25" and plan["max_requests"] == 40
    order = plan["order"]
    assert [e["seq"] for e in order] == list(range(1, 33))
    by_lesson: dict[str, list[dict[str, Any]]] = {}
    for e in order:
        by_lesson.setdefault(e["lesson"], []).append(e)
    assert len(by_lesson) == 8
    for entries in by_lesson.values():
        assert sorted((e["rubric"], e["rep"]) for e in entries) == [("A", 1), ("A", 2), ("B", 1), ("B", 2)]
        firsts = [min((e for e in entries if e["rep"] == rep), key=lambda e: e["seq"])["rubric"] for rep in (1, 2)]
        assert sorted(firsts) == ["A", "B"]  # each rubric goes first once per lesson


def test_expected_findings_and_references_cannot_reach_the_examiner() -> None:
    lessons_raw, *_ = _frozen()
    tree = ast.parse((API / "scripts" / "examiner_calibration.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]  # the module docstring describes the rule; the code must not touch those files
    code_text = " ".join([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                         + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)]
                         + [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)])
    for word in ("expected", "manifest", "reference", "build_lessons"):
        assert word not in code_text.replace("unexpected", ""), word
    expected = json.loads((RECORDS / "expected.json").read_text(encoding="utf-8"))
    for lesson in json.loads(lessons_raw)["lessons"]:
        assert set(lesson) == cal.LESSON_FIELDS
        prompt = critic_user(lesson["problem_text"], ModelSolution.model_validate(lesson["solution"]), [])
        review = expected["lessons"][lesson["key"]]
        assert review["math_truth"][:40] not in prompt and review["category"] not in prompt


# --- 4. the runner's guard and stopping ----------------------------------------------------------------------

async def test_the_runner_stops_at_the_request_limit_and_reports_the_rest_as_not_run(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.examiner_live_validation as live
    lessons_raw, ls, plan_raw, _ = _frozen()
    plan = json.loads(plan_raw)
    plan["max_requests"] = 3
    raw_plan = json.dumps(plan)
    monkeypatch.setattr(cal, "MAX_REQUESTS", 3)
    monkeypatch.setattr(live, "preflight", lambda settings: [])

    async def no_ledger(container: Any) -> dict[str, Any]:
        return {}

    async def aclose() -> None:
        return None

    async def status() -> Any:
        return SimpleNamespace(spent_sgd=Decimal("0.4"), reserved_sgd=Decimal(0))

    monkeypatch.setattr(live, "ledger", no_ledger)
    monkeypatch.setattr(cal, "build_container", lambda settings: SimpleNamespace(
        gateway=object(), aclose=aclose, budget=SimpleNamespace(status=status)))
    seen: list[tuple[str, str, int]] = []

    async def fake_critique(gateway: Any, ctx: CallContext, problem: str, solution: ModelSolution, *,
                            claims: modular_claims.Analysis, system: str) -> Any:
        assert ctx.purpose == "critique"
        try:
            spend_guard.before_reserve(Decimal("0.01"), purpose=ctx.purpose, model="m")
        except SessionAllowanceExceeded:
            return None
        seen.append((problem[:10], system[:20], id(claims)))
        return critic.CritiqueResult(Critique(verdict="correct", issues=[], confidence=0.9), Decimal("0.001"))

    monkeypatch.setattr(cal, "critique_solution", fake_critique)
    out = tmp_path / "results.json"
    code = await cal.run(lessons_raw, ls, raw_plan, hashlib.sha256(raw_plan.encode()).hexdigest(), out, False)
    assert code == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    rows = report["judgements"]
    assert len(seen) == 3 and len(rows) == 32
    assert rows[3]["examiner"] == "refused by the session guard"
    assert all(r["examiner"].startswith("not_run") for r in rows[4:])
    assert report["guard"]["requests_allowed"] == 3 and report["guard"]["prior_sgd"] == "0"  # a new session
    assert seen[0][1] == RUBRICS[plan["order"][0]["rubric"]][:20]
    assert seen[0][2] == seen[1][2]  # the same analysis (same tool notes) for both arms of a lesson


async def test_the_runner_refuses_before_anything_when_isolation_fails(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import scripts.examiner_live_validation as live
    lessons_raw, ls, plan_raw, ps = _frozen()
    monkeypatch.setattr(live, "preflight", lambda settings: ["database is not the isolated one"])
    monkeypatch.setattr(cal, "build_container", lambda settings: pytest.fail("must not build a container"))
    assert await cal.run(lessons_raw, ls, plan_raw, ps, tmp_path / "o.json", False) == 3
    assert not (tmp_path / "o.json").exists()
