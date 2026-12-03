"""The fresh chain-context runner (scripts/freshcc_evaluation.py): strict request bounds, both caps, the stop rule,
the frozen-input checks and that it never reads references. No provider."""

from __future__ import annotations

import ast
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.freshcc_evaluation as fc
from app.diagnostics.spend_guard import SessionAllowanceExceeded
from app.providers.catalog import cost_sgd
from tests.conftest import REPLAY_FX_USD_TO_SGD
from tests.replay import replay_catalog

API = Path(__file__).resolve().parents[1]
# The tracked catalogue (same reasoning model, prices and limits as the live run), not the machine's config/models.json.
SPEC = replay_catalog().for_tier("reasoning")
FX = REPLAY_FX_USD_TO_SGD


def test_the_request_bound_is_strict_for_plain_thinking_and_repair_rounds() -> None:
    messages = [SimpleNamespace(content="Hệ thống."), SimpleNamespace(content="Giải: $x^2 = 4$ — ở đây có dấu.")]
    plain, in_tokens, out_tokens = fc.request_bound(SPEC, FX, messages, 1000, 8000, False)
    assert out_tokens == min(8000, SPEC.max_output_tokens)
    # every byte of every message counts as a token, plus schema, template margin and a whole repair round
    assert in_tokens == sum(len(m.content.encode()) for m in messages) + 1000 + 2000 + 6000 * 4 + 1500 * 4 + 1000
    assert plain == Decimal(cost_sgd(SPEC, in_tokens, out_tokens, FX))
    thinking, _, out_thinking = fc.request_bound(SPEC, FX, messages, 1000, 8000, True)
    assert out_thinking == SPEC.thinking_max_output_tokens and thinking > plain
    with pytest.raises(RuntimeError):
        fc.request_bound(SimpleNamespace(pricing=None), FX, messages, 0, 10, False)


def test_the_guard_enforces_both_caps_with_pending_requests_at_their_bound() -> None:
    caps = {"total": (Decimal("1.00"), Decimal("0.50")), "generation": (Decimal("0.60"), Decimal("0.50"))}
    guard = fc.TaskGuard(caps, fc.GENERATION_PURPOSES)
    guard.bound = Decimal("0.06")
    guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")  # 0.50 + 0.06 ≤ 0.60
    guard.reserved(uuid.uuid4(), Decimal("0.01"))
    assert sum(guard.pending.values()) == Decimal("0.06")  # pending at its BOUND, not its reservation
    with pytest.raises(SessionAllowanceExceeded):  # 0.56 + 0.06 > 0.60 (generation), though ≤ 1.00 (total)
        guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    assert guard.refused[-1]["why"] == "cap: generation"
    with pytest.raises(SessionAllowanceExceeded):
        fc.TaskGuard({"total": (Decimal("1.00"), Decimal(0))}, fc.JUDGE_PURPOSES).before_reserve(
            Decimal("0.01"), purpose="solve", model="m")  # purpose not allowed in judging
    with pytest.raises(SessionAllowanceExceeded):
        examiner = fc.TaskGuard({"total": (Decimal("1.00"), Decimal("0.98"))}, fc.JUDGE_PURPOSES)
        examiner.bound = Decimal("0.03")
        examiner.before_reserve(Decimal("0.001"), purpose="critique", model="m")


def test_the_stop_rule_counts_only_usable_complete_outputs() -> None:
    def rec(usable: bool, notes: int, status: str = "complete") -> dict[str, object]:
        return {"usable": usable, "checker": {"equality_status": status, "equality_notes": ["n"] * notes}}

    records = [rec(True, 1)] * 4 + [rec(True, 0)] * 2 + [rec(False, 0), rec(True, 2, "timeout")]
    assert fc.coverage(records) == {"usable": 6, "note_bearing": 4, "clean": 2} and not fc.stop_reached(
        fc.coverage(records))
    assert fc.stop_reached(fc.coverage([*records, rec(True, 0)]))


def test_the_manifest_carries_only_the_problem() -> None:
    import json

    problem = {"key": "H1", "id": "x", "problem_text": "Tính $1+1$.", "topic": "algebra",
               "input_sha256": fc.sha256("Tính $1+1$.")}
    good = {"equality_source_sha256": fc.EXPECTED_CHECKER_SHA256, "problems": [problem]}
    assert fc.check_manifest(json.dumps(good)) == [problem]
    for bad in ({**good, "equality_source_sha256": "0" * 64},
                {**good, "problems": [{**problem, "reference_answer": "2"}]},
                {**good, "problems": [{**problem, "problem_text": "Tính $1+2$."}]}):
        with pytest.raises(SystemExit):
            fc.check_manifest(json.dumps(bad))


def test_the_runner_never_reads_references_or_assessments() -> None:
    tree = ast.parse((API / "scripts" / "freshcc_evaluation.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]  # the docstring may describe what is never read
    text = " ".join([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                    + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)])
    for word in ("references", "pool.json", "assessment", "ground_truth", "reference_answer", "required_findings"):
        assert word not in text, word


def test_the_frozen_candidate_is_the_reported_one() -> None:
    import hashlib

    assert hashlib.sha256((API / "app/verification/equality_claims.py").read_bytes()).hexdigest() == \
        fc.EXPECTED_CHECKER_SHA256


async def test_the_gateway_wrapper_sets_the_bound_and_refuses_other_inputs() -> None:
    from app.providers.base import ChatMessage
    from app.providers.gateway import CallContext
    from app.solvers import prompts
    from app.solvers.schemas import ModelSolution

    class Inner:
        catalog = replay_catalog()
        calls = 0

        async def structured(self, **kwargs: object) -> str:
            Inner.calls += 1
            return "sent"

    problem = "Tính $1+1$."
    guard = fc.TaskGuard({"total": (Decimal("1.00"), Decimal(0)), "generation": (Decimal("0.60"), Decimal(0))},
                         fc.GENERATION_PURPOSES)
    gateway = fc.BoundGateway(Inner(), guard, FX, problem_prompts={prompts.solve_user(problem)})
    good = [ChatMessage(role="system", content="S"), ChatMessage(role="user", content=prompts.solve_user(problem))]
    common = {"tier": "reasoning", "ctx": CallContext("solve", None, uuid.uuid4()), "output": ModelSolution,
              "max_tokens": 8000, "schema_name": "solution", "thinking": False}
    assert await gateway.structured(messages=good, **common) == "sent"
    expected, _, _ = fc.request_bound(SPEC, FX, good, len(__import__("json").dumps(
        ModelSolution.model_json_schema()).encode()), 8000, False)
    assert guard.bound == expected and gateway.sent[-1]["bound_sgd"] == str(expected)
    bad = [good[0], ChatMessage(role="user", content=prompts.solve_user(problem) + " Đáp án: 2.")]
    with pytest.raises(RuntimeError):
        await gateway.structured(messages=bad, **common)
    assert Inner.calls == 1 and gateway.sent[-1]["refused"]


@pytest.mark.usefixtures("tracked_runner_config")
async def test_generate_refuses_offline_before_touching_the_session(tmp_path: Path) -> None:
    import argparse
    import json

    frozen = tmp_path / "frozen.json"
    assert fc.freeze(argparse.Namespace(inputs=[], out=frozen)) == 0
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"equality_source_sha256": fc.EXPECTED_CHECKER_SHA256, "problems": []}))
    session = tmp_path / "session.json"
    with pytest.raises(SystemExit, match="isolation"):
        await fc.generate(argparse.Namespace(frozen=frozen, manifest=manifest, session=session, out=tmp_path / "o"))
    assert not session.exists()


def test_only_a_cap_refusal_stops_the_task() -> None:
    guard = fc.TaskGuard({"total": (Decimal("1.00"), Decimal(0)), "generation": (Decimal("0.60"), Decimal(0))},
                         fc.GENERATION_PURPOSES)
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.004"), purpose="hints", model="m")  # refused, never reserved or sent
    assert guard.refused and not fc.cap_refused(guard) and guard.requests == 0
    guard.bound = Decimal("0.61")
    with pytest.raises(SessionAllowanceExceeded):
        guard.before_reserve(Decimal("0.01"), purpose="solve", model="m")
    assert fc.cap_refused(guard)
