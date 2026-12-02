"""The fresh real-output evaluation runner (scripts/fresh_algebra_evaluation.py): one shared session allowance across
phases and processes, the purpose allowlist, first-attempt-only generation, request isolation between the two arms,
and refusal of anything not frozen. No provider: a scripted in-process provider and the isolated test database."""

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

import scripts.fresh_algebra_evaluation as fresh
from app.agents.critic import CRITIC_SYSTEM
from app.container import Container
from app.diagnostics.spend_guard import SessionAllowanceExceeded
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims

from .conftest import ScriptedProvider
from .test_solving import FORMAL_REPLY, GOOD

API = Path(__file__).resolve().parents[1]
PROBLEM = "Giải phương trình $x^2 - 5x + 6 = 0$."


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture(autouse=True)
def _frozen_checker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fresh, "EQUALITY_SOURCE_SHA256", fresh.equality_source_sha256())


def manifest(*keys: str, extra: dict[str, Any] | None = None) -> str:
    problems = [{"key": k, "id": f"dev/{k}", "problem_text": PROBLEM, "topic": "algebra",
                 "input_sha256": sha(PROBLEM), **(extra or {})} for k in keys]
    return json.dumps({"equality_source_sha256": fresh.EQUALITY_SOURCE_SHA256, "problems": problems})


# --- the session and its guard ---------------------------------------------------------------------------------------

def test_the_guard_allows_only_the_phase_purposes() -> None:
    guard = fresh.SessionGuard(Decimal("1.50"), Decimal(0), 0, 30, fresh.GENERATION_PURPOSES)
    for purpose in ("hints", "edit", "classify", "ocr", "critique", "tutor"):
        with pytest.raises(SessionAllowanceExceeded):
            guard.before_reserve(Decimal("0.01"), purpose=purpose, model="m")
    guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    guard.before_reserve(Decimal("0.01"), purpose="formalize", model="m")
    judge = fresh.SessionGuard(Decimal("1.50"), Decimal(0), 0, 48, fresh.JUDGE_PURPOSES)
    with pytest.raises(SessionAllowanceExceeded):
        judge.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    assert guard.requests == 2 and len(guard.refused) == 6 and guard.sent_purposes == ["solve", "formalize"]


def test_the_guard_counts_earlier_requests_and_pending_reservations() -> None:
    guard = fresh.SessionGuard(Decimal("1.50"), Decimal("1.00"), 29, 30, fresh.GENERATION_PURPOSES)
    guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")  # request 30 of 30
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    money = fresh.SessionGuard(Decimal("1.50"), Decimal("1.00"), 0, 48, fresh.GENERATION_PURPOSES)
    money.reserved(uuid.uuid4(), Decimal("0.45"))  # an open reservation counts in full
    with pytest.raises(SessionAllowanceExceeded):
        money.before_reserve(Decimal("0.06"), purpose="solve", model="m")


def test_one_session_only_with_the_frozen_limits(tmp_path: Path) -> None:
    path = tmp_path / "session.json"
    assert fresh.main(["init-session", "--session", str(path)]) == 0
    assert fresh.main(["init-session", "--session", str(path)]) == 3  # no replacement session
    session = json.loads(path.read_text())
    assert {k: session[k] for k in fresh.LIMITS} == {"cap_sgd": "1.50", "max_generation_runs": 8,
                                                      "max_judgments": 16, "max_requests": 48,
                                                      "generation_phase_max_requests": 30}
    path.write_text(json.dumps({**session, "max_requests": 60}))
    with pytest.raises(SystemExit, match="limits"):
        fresh.read_session(path)


# --- frozen inputs ---------------------------------------------------------------------------------------------------

def test_the_manifest_is_refused_unless_frozen_and_problem_only() -> None:
    raw = manifest("P1", "P2")
    assert [p["key"] for p in fresh.check_manifest(raw, sha(raw))] == ["P1", "P2"]
    with pytest.raises(SystemExit, match="hash"):
        fresh.check_manifest(raw, sha(raw + " "))
    with_label = manifest("P1", extra={"reference_answer": "x = 2"})
    with pytest.raises(SystemExit, match="unexpected fields"):
        fresh.check_manifest(with_label, sha(with_label))
    changed = raw.replace("x^2 - 5x", "x^2 - 4x")
    with pytest.raises(SystemExit, match="changed text"):
        fresh.check_manifest(changed, sha(changed))
    too_many = manifest(*[f"P{i}" for i in range(9)])
    with pytest.raises(SystemExit, match="more problems"):
        fresh.check_manifest(too_many, sha(too_many))
    other = json.dumps({**json.loads(raw), "equality_source_sha256": "0" * 64})
    with pytest.raises(SystemExit, match="another checker"):
        fresh.check_manifest(other, sha(other))


def test_the_runner_never_reads_references_labels_or_expectations() -> None:
    tree = ast.parse((API / "scripts" / "fresh_algebra_evaluation.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]  # the module docstring may describe what is never read
    names = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)] + \
        [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)] + \
        [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)] + \
        [a.arg for n in ast.walk(tree) if isinstance(n, ast.arguments) for a in n.args]
    text = " ".join(names).replace("unexpected", "").replace("expected_sha", "")
    for word in ("reference", "ground_truth", "expected.json", "label", "official", "answer_status"):
        assert word not in text, word


def lesson_set(*keys: str) -> tuple[str, dict[str, Any]]:
    solution = ModelSolution.model_validate(json.loads(GOOD))
    from app.diagnostics.evidence import digest

    lessons = [{"key": k, "problem_text": PROBLEM, "solution": solution.model_dump(mode="json"),
                "solution_digest": digest(solution)} for k in keys]
    raw = json.dumps({"lessons": lessons})
    return raw, {lesson["key"]: lesson for lesson in lessons}


def plan_for(raw_lessons: str, inputs: dict[str, Any], order: list[tuple[str, str]]) -> str:
    return json.dumps({"lessons_sha256": sha(raw_lessons), "rubric_a_sha256": fresh.RUBRIC_A_SHA256,
                       "equality_source_sha256": fresh.EQUALITY_SOURCE_SHA256, "inputs": inputs,
                       "order": [{"seq": i + 1, "lesson": k, "arm": a} for i, (k, a) in enumerate(order)]})


async def test_the_plan_is_exactly_one_judgement_per_arm_per_lesson() -> None:
    raw, lessons = lesson_set("L1", "L2")
    _, records = await fresh.precompute(lessons)
    inputs = {k: r["user_sha256"] for k, r in records.items()}
    good = plan_for(raw, inputs, [("L1", "OFF"), ("L2", "ON"), ("L2", "OFF"), ("L1", "ON")])
    assert fresh.check_frozen(raw, sha(raw), good, sha(good)) == []
    repeated = plan_for(raw, inputs, [("L1", "OFF"), ("L1", "OFF"), ("L2", "ON"), ("L2", "OFF"), ("L1", "ON")])
    assert "plan is not exactly one judgement per arm per lesson" in fresh.check_frozen(raw, sha(raw), repeated,
                                                                                         sha(repeated))
    labelled = json.dumps({"lessons": [{**json.loads(raw)["lessons"][0], "expected": "has_issues"}]})
    assert any("unexpected fields" in p for p in fresh.check_frozen(labelled, sha(labelled), good, sha(good)))


async def test_the_arms_differ_only_by_appended_equality_notes() -> None:
    from app.agents.critic import critic_user
    from app.verification import modular_claims

    problem = "Cho $a + b = 2$. Tính $P = a^2 + b^2$."
    solution = ModelSolution.model_validate({**json.loads(GOOD), "parts": [{
        **json.loads(GOOD)["parts"][0], "steps": ["Ta có $(a+1)^2 = a^2 + 2a + 2$."]}]})
    claims = await modular_claims.analyse_bounded(solution)
    equalities = await equality_claims.analyse_bounded(problem, solution)
    off = critic_user(problem, solution, fresh.arm_notes("OFF", claims, equalities))
    on = critic_user(problem, solution, fresh.arm_notes("ON", claims, equalities))
    assert equality_claims.examiner_notes(equalities) and off != on
    assert fresh.arm_notes("ON", claims, equalities)[:len(modular_claims.examiner_notes(claims))] == \
        modular_claims.examiner_notes(claims)
    assert fresh.arm_equalities("OFF", equalities).checks == []
    plain = ModelSolution.model_validate(json.loads(GOOD))
    none = await equality_claims.analyse_bounded(PROBLEM, plain)
    claims_plain = await modular_claims.analyse_bounded(plain)
    assert critic_user(PROBLEM, plain, fresh.arm_notes("OFF", claims_plain, none)) == \
        critic_user(PROBLEM, plain, fresh.arm_notes("ON", claims_plain, none))  # identical-input control


async def test_the_recording_gateway_refuses_requests_that_differ_from_the_frozen_ones() -> None:
    from app.providers.base import ChatMessage
    from app.providers.gateway import CallContext

    class Inner:
        async def structured(self, **kwargs: Any) -> str:
            return "sent"

    gateway = fresh.RecordingGateway(Inner())
    gateway.expected = (sha(CRITIC_SYSTEM), sha("frozen input"))
    ctx = CallContext("critique", None, None)
    assert await gateway.structured(ctx=ctx, messages=[ChatMessage(role="system", content=CRITIC_SYSTEM),
                                                       ChatMessage(role="user", content="frozen input")]) == "sent"
    with pytest.raises(RuntimeError):
        await gateway.structured(ctx=ctx, messages=[ChatMessage(role="system", content=CRITIC_SYSTEM + " "),
                                                    ChatMessage(role="user", content="frozen input")])
    generation = fresh.RecordingGateway(Inner(), problem_prompts={"the problem prompt"})
    solve = CallContext("solve", None, None)
    assert await generation.structured(ctx=solve, messages=[ChatMessage(role="system", content="s"),
                                                            ChatMessage(role="user", content="the problem prompt")])
    with pytest.raises(RuntimeError):  # anything added to the problem (notes, an answer) is never sent
        await generation.structured(ctx=solve, messages=[
            ChatMessage(role="system", content="s"), ChatMessage(role="user", content="the problem prompt. x = 2")])
    assert [r.get("refused") is None for r in generation.sent] == [True, False]


# --- end to end with a scripted provider and the test database -------------------------------------------------------

def _wire(monkeypatch: pytest.MonkeyPatch, container: Container) -> None:
    async def keep_open() -> None:
        return None

    shared = SimpleNamespace(gateway=container.gateway, db=container.db, budget=container.budget, aclose=keep_open)
    monkeypatch.setattr("app.container.build_container", lambda settings: shared)
    monkeypatch.setattr("app.config.get_settings", lambda: container.settings)
    monkeypatch.setattr(fresh, "preflight_or_refuse", lambda settings: None)


async def test_generation_is_one_first_attempt_per_problem_and_a_failure_counts(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, container: Container, provider: ScriptedProvider) -> None:
    _wire(monkeypatch, container)
    raw = manifest("P1", "P2")
    (tmp_path / "m.json").write_text(raw)
    session = tmp_path / "session.json"
    assert fresh.main(["init-session", "--session", str(session)]) == 0
    provider.push(FORMAL_REPLY)
    provider.push(GOOD)  # P1: one solve call, usable
    provider.push(FORMAL_REPLY)
    provider.push("not json")
    provider.push("still not json")  # P2: the bounded JSON repair fails too: a failed generation, never rerun
    args = ["generate", "--manifest", str(tmp_path / "m.json"), "--expect-sha256", sha(raw), "--session",
            str(session), "--out", str(tmp_path / "gen")]
    assert await fresh.generate(fresh.parse_args(args)) == 0
    p1 = json.loads((tmp_path / "gen" / "P1.json").read_text())
    p2 = json.loads((tmp_path / "gen" / "P2.json").read_text())
    assert p1["solution"] is not None and p1["attempts"] == 1, p1["run_error"]
    sent = [r for r in p1["requests_sent"] if r["purpose"] in fresh.GENERATION_PURPOSES]
    assert [r["purpose"] for r in p1["requests_sent"]] == ["formalize", "solve", "hints"]  # hints: refused below
    assert [r["purpose"] for r in sent] == ["formalize", "solve"]  # no classify, examiner or revision
    assert all(r["first_user_is_problem_prompt"] for r in sent)
    assert [r["purpose"] for r in p1["ledger_rows"]] == ["formalize", "solve"]  # nothing else reserved or sent
    assert [r["purpose"] for r in p1["guard"]["refused"]] == ["hints"]  # accepted without examiner: hints refused
    assert p2["solution"] is None and p2["state"] == "failed"
    # formalization round, then the solve round and its one bounded JSON repair
    assert [r["outcome"] for r in p2["returned_rounds"]] == ["valid", "schema_invalid", "schema_invalid"]
    assert p2["returned_rounds"][1]["returned_content"]["text"] == "not json"  # what the model returned, kept
    state = json.loads(session.read_text())
    assert [(r["key"], r["usable"]) for r in state["generation_runs"]] == [("P1", True), ("P2", False)]
    # the allowance persists across processes: a new process reads the session's spend and requests from the ledger
    usage = await fresh.session_usage(container, state)
    assert usage["requests"] == 5 and usage["open_reservations"] == 0 and usage["spent_or_reserved_sgd"] > 0
    requests_before = len(provider.requests)
    assert await fresh.generate(fresh.parse_args(args)) == 0  # a second run never regenerates a registered problem
    assert len(provider.requests) == requests_before


async def test_generation_stops_at_the_phase_request_limit(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, container: Container, provider: ScriptedProvider) -> None:
    _wire(monkeypatch, container)
    monkeypatch.setattr(fresh, "GENERATION_PHASE_MAX_REQUESTS", 3)
    raw = manifest("P1", "P2")
    (tmp_path / "m.json").write_text(raw)
    session = tmp_path / "session.json"
    fresh.main(["init-session", "--session", str(session)])
    for reply in (FORMAL_REPLY, "not json", "still not json"):
        provider.push(reply)
    assert await fresh.generate(fresh.parse_args([
        "generate", "--manifest", str(tmp_path / "m.json"), "--expect-sha256", sha(raw), "--session", str(session),
        "--out", str(tmp_path / "gen")])) == 0
    state = json.loads(session.read_text())
    assert [r["key"] for r in state["generation_runs"]] == ["P1"]  # P2 never started: 3 of 3 requests used


async def test_judging_is_paired_registered_and_stops_at_the_request_limit(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, container: Container, provider: ScriptedProvider) -> None:
    _wire(monkeypatch, container)
    raw, lessons = lesson_set("L1", "L2")
    _, records = await fresh.precompute(lessons)
    plan = plan_for(raw, {k: r["user_sha256"] for k, r in records.items()},
                    [("L1", "OFF"), ("L2", "ON"), ("L2", "OFF"), ("L1", "ON")])
    (tmp_path / "l.json").write_text(raw)
    (tmp_path / "p.json").write_text(plan)
    session = tmp_path / "session.json"
    fresh.main(["init-session", "--session", str(session)])
    monkeypatch.setattr(fresh, "MAX_REQUESTS", 3)
    out = tmp_path / "results.json"
    judge_args = fresh.parse_args([
        "judge", "--lessons", str(tmp_path / "l.json"), "--expect-lessons-sha256", sha(raw), "--plan",
        str(tmp_path / "p.json"), "--expect-plan-sha256", sha(plan), "--session", str(session), "--out", str(out)])
    assert await fresh.judge(judge_args) == 0
    result = json.loads(out.read_text())
    rows = result["judgements"]
    assert [isinstance(r["examiner"], dict) for r in rows] == [True, True, True, False]
    assert rows[3]["examiner"] == "not_run (request limit reached)"
    assert all(r["identical_input_control"] for r in rows)  # no equality note on these lessons
    for r in rows[:3]:
        assert [s["system_sha256"] for s in r["sent"]] == [sha(CRITIC_SYSTEM)]
        assert [s["last_user_sha256"] for s in r["sent"]] == [r["user_sha256"]]
        assert r["guard"]["purposes_allowed"] == ["critique"]
    state = json.loads(session.read_text())
    assert [(j["lesson"], j["arm"]) for j in state["judgments"]] == [("L1", "OFF"), ("L2", "ON"), ("L2", "OFF")]
    changed = raw.replace("x^2 - 5x + 6", "x^2 - 5x + 7")
    (tmp_path / "l.json").write_text(changed)
    assert await fresh.judge(judge_args) == 3
