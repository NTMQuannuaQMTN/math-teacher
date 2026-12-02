"""Regression for the 2026-11-29 withheld geometry lesson (stored question 18fa6d70 = ptnk-2026-chuyen/4, a TEST-split
benchmark item: its captured rows are used here only to check the acceptance decision and the finding/version
association, never shown to the solver).

Diagnosis (docs/math-agent/math-teacher-difficult-geometry-fix-report.md):
- every thinking solve of this question (3 of 3) stopped at the 24,000-token output limit with no answer; the plain
  fallback attempts wrote invalid proofs; the examiner's blocking findings on them are justified and were attached to
  the exact version reviewed; withholding was correct.
- the same chain is captured for the DEV item hcm-2025-chuyen/3a (four-topic replay run 7), whose plain reply at
  temperature 0.2 repeated two sentences verbatim until its 8,000-token limit.
- the change: a reasoning round samples at no less than the model's documented thinking-mode temperature
  (ModelSpec.thinking_min_temperature; 0.6 for qwen3.8:27b). Nothing else in the pipeline changes.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import text

from app.agents.critic import CriticIssue, Critique
from app.agents.orchestrator import SolveInput
from app.config import Settings
from app.container import Container, build_container
from app.diagnostics.evidence import digest
from app.models import Base
from app.providers.base import ChatMessage
from app.providers.catalog import ModelCatalog
from app.providers.gateway import CallContext
from app.solvers.schemas import Formalization, ModelSolution
from app.tools.sandbox import run_check
from app.verification import acceptance
from app.verification.verdict import verify_solution
from tests.conftest import ScriptedProvider
from tests.replay import ReplayProvider, load_run, replay_catalog, replay_orchestrator, replay_settings

API_DIR = Path(__file__).resolve().parent.parent
CAPTURED = json.loads((Path(__file__).resolve().parent / "fixtures" / "geometry_fix_2026_11_29" / "captured_runs.json")
                      .read_text(encoding="utf-8"))
FINDING = re.compile(r"^(Sai|Thiếu lập luận|Trình bày) \(Ý (\w\)) bước (\d+)\): (.*)$", re.S)
SEVERITY = {"Sai": "error", "Thiếu lập luận": "gap", "Trình bày": "presentation"}
CTX = CallContext(purpose="test", user_id=None)
MSG = [ChatMessage(role="user", content="1+1?")]


class Answer(BaseModel):
    value: int


# --- the change: thinking-round temperature ---------------------------------------------------------------------

async def test_reasoning_round_uses_the_thinking_temperature_floor(container: Container, provider: ScriptedProvider
                                                                   ) -> None:
    assert container.gateway is not None
    container.gateway.catalog.spec("reason-test").thinking_min_temperature = 0.6
    provider.push("not json")       # the reasoning round's reply is unusable → one JSON repair round
    provider.push('{"value": 3}')
    await container.gateway.structured(tier="reasoning", ctx=CTX, messages=MSG, output=Answer, max_tokens=500,
                                       schema_name="answer", temperature=0.2, thinking=True)
    first, repair = provider.requests
    assert (first.thinking, first.temperature) == (True, 0.6)
    assert (repair.thinking, repair.temperature) == (False, 0.2)  # a repair has no reasoning: caller's value


@pytest.mark.parametrize(("thinking", "temperature", "expected"), [
    (False, 0.2, 0.2),   # plain call: unchanged
    (None, 0.2, 0.2),    # provider default (no flag sent): unchanged
    (True, 0.8, 0.8),    # a caller already above the floor keeps its value (a floor, not an override)
    (True, 0.0, 0.6),
])
async def test_floor_applies_only_to_reasoning_rounds(container: Container, provider: ScriptedProvider,
                                                      thinking: bool | None, temperature: float, expected: float
                                                      ) -> None:
    assert container.gateway is not None
    container.gateway.catalog.spec("reason-test").thinking_min_temperature = 0.6
    provider.push('{"value": 1}')
    await container.gateway.structured(tier="reasoning", ctx=CTX, messages=MSG, output=Answer, max_tokens=500,
                                       schema_name="answer", temperature=temperature, thinking=thinking)
    assert provider.requests[0].temperature == expected


async def test_model_without_the_setting_keeps_the_callers_temperature(container: Container,
                                                                       provider: ScriptedProvider) -> None:
    assert container.gateway is not None
    assert container.gateway.catalog.spec("reason-test").thinking_min_temperature is None
    provider.push('{"value": 1}')
    await container.gateway.structured(tier="reasoning", ctx=CTX, messages=MSG, output=Answer, max_tokens=500,
                                       schema_name="answer", temperature=0.2, thinking=True)
    assert (provider.requests[0].thinking, provider.requests[0].temperature) == (True, 0.2)


@pytest.mark.parametrize("name", ["models.example.json", "models.json"])
def test_shipped_catalog_sets_the_floor_for_the_reasoning_model_only(name: str) -> None:
    path = API_DIR / "config" / name
    if not path.exists():
        pytest.skip(f"{name} is local configuration")
    catalog = ModelCatalog.model_validate(json.loads(path.read_text(encoding="utf-8")))
    floors = {m.id: m.thinking_min_temperature for m in catalog.models}
    # The floor is experimental: a machine's own catalogue may leave it unset (removed locally 2026-11-29).
    assert floors.pop("qwen3.8:27b") in ((0.6,) if name == "models.example.json" else (0.6, None))
    assert set(floors.values()) == {None}
    # unchanged by this fix: the reasoning output limit, timeout, structured mode
    spec = catalog.spec("qwen3.8:27b")
    assert (spec.thinking_max_output_tokens, spec.thinking_timeout_seconds, spec.structured_output) == (24000, 840,
                                                                                                       "none")


# --- the demonstrated chain on a DEV item: thinking cut at its limit, plain loop, withheld ------------------------

async def replay_run7(settings: Settings, floor: float | None) -> tuple[Any, ReplayProvider]:
    run = load_run(7)  # hcm-2025-chuyen/3a (dev split)
    catalog = replay_catalog()
    catalog.spec("qwen3.8:27b").thinking_min_temperature = floor
    provider = ReplayProvider(run["calls"])
    c = build_container(replay_settings(settings, run), provider=provider, catalog=catalog)
    async with c.db.engine.begin() as conn:
        await conn.execute(text("TRUNCATE " + ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
                                + " RESTART IDENTITY CASCADE"))
    try:
        outcome = await replay_orchestrator(c).run_solve(SolveInput(run["problem_text"], [run["topic"]], None))
    finally:
        await c.aclose()
    return outcome, provider


async def test_captured_dev_chain_changes_only_the_reasoning_rounds_temperature(settings: Settings) -> None:
    run = load_run(7)
    cut = [c for c in run["calls"] if c["schema"] == "solution" and c["finish_reason"] == "length"]
    assert [(c["completion_tokens"], len(c["content"])) for c in cut] == [(24000, 0), (8000, 18700)]
    looped = cut[1]["content"]
    tail = looped[-3000:]
    assert tail.count("Ta có $\\\\widehat{AMB} = \\\\widehat{ACB} + \\\\widehat{CAM}$") >= 10  # verbatim loop

    before, p_before = await replay_run7(settings, None)
    after, p_after = await replay_run7(settings, 0.6)
    shape = [(r.schema_name, r.thinking, r.temperature) for r in p_before.requests]
    changed = [(r.schema_name, r.thinking, r.temperature) for r in p_after.requests]
    assert ("solution", True, 0.2) in shape
    assert changed == [(s, t, 0.6 if t is True else temp) for s, t, temp in shape]
    # identical replies give identical decisions: the invalid proof is still withheld, nothing else moved
    for o in (before, after):
        assert o.acceptance is not None
        assert (o.acceptance.reason, o.acceptance.unresolved) == ("blocking_findings", "proof")
        assert o.hints == []
    assert digest(before.best.solution) == digest(after.best.solution)
    assert before.acceptance.findings == after.acceptance.findings
    assert [(r.max_tokens, r.timeout_seconds) for r in p_before.requests] == \
        [(r.max_tokens, r.timeout_seconds) for r in p_after.requests]


# --- the captured failure itself (test item: acceptance and version association only) -----------------------------

def critique_from(findings: list[str]) -> tuple[Critique, list[str]]:
    issues, other = [], []
    for f in findings:
        m = FINDING.match(f)
        if m is None:
            other.append(f)  # a mechanical defect (e.g. the repeated-step detector), not an examiner issue
            continue
        issues.append(CriticIssue(part=m.group(2), step=int(m.group(3)), severity=SEVERITY[m.group(1)],
                                  explanation_vi=m.group(4)[:1500]))
    return Critique(verdict="has_issues", issues=issues, confidence=0.8), other


@pytest.mark.parametrize("n", [0, 1])
def test_captured_findings_belong_to_the_version_that_was_reviewed(n: int) -> None:
    run = CAPTURED["runs"][n]
    solution = ModelSolution.model_validate(run["withheld_attempt"]["solution"])
    record = run["acceptance"]
    assert digest(solution) == record["reviewed_digest"] == record["solution_digest"]
    assert record["examiner"] == "reviewed" and record["on_deleted_steps"] == []
    steps = {p.label: len(p.steps) for p in solution.parts}
    critique, _ = critique_from(record["findings"])
    assert critique.issues
    for issue in critique.issues:  # each finding names a step that exists in the shown version
        assert issue.part in steps and 1 <= (issue.step or 1) <= steps[issue.part]


@pytest.mark.parametrize("n", [0, 1])
async def test_captured_attempt_stays_withheld(n: int) -> None:
    run = CAPTURED["runs"][n]
    formal = Formalization.model_validate(run["formalization"])
    solution = ModelSolution.model_validate(run["withheld_attempt"]["solution"])
    verdicts, evidence, status = await verify_solution(formal, solution, run_check)
    assert status == run["acceptance"]["attempt_status"]  # same tool result as live
    assert status != "VERIFIED"  # sampled figures never certify the written proof
    critique, defects = critique_from(run["acceptance"]["findings"])
    decision = acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence,
                                 critique=critique, reviewed_digest=digest(solution), defects=defects)
    assert (decision.reason, decision.unresolved) == ("blocking_findings", "proof") and not decision.accepted
    # an examiner reading an EARLIER version does not clear these findings either
    stale = acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence,
                              critique=Critique(verdict="correct", issues=[], confidence=0.9), reviewed_digest="other",
                              defects=defects, carried=critique.issues)
    assert stale.withheld and stale.examiner == "earlier_version"


def test_captured_failure_chain_is_the_output_limit() -> None:
    """The fact the diagnosis rests on, from the ledger rows of both runs."""
    for run in CAPTURED["runs"]:
        solve = [c for c in run["ledger"] if c["purpose"] == "solve"]
        assert solve[0]["completion_tokens"] == 24000  # the reasoning call: cut at its limit
        assert run["trace"][2] == {**run["trace"][2], "state": "solve", "thinking": True,
                                   "error": "invalid_model_output"}
        assert all(not t.get("thinking") for t in run["trace"][3:] if t["state"] in ("solve", "revise"))


# --- a valid related case stays usable ------------------------------------------------------------------------------

VALID_PART_A = {
    "solved": True, "unsolved_reason_vi": None,
    "approach_vi": "Dùng tính chất hai tiếp tuyến cắt nhau, hệ thức lượng trong tam giác vuông và tam giác đồng dạng.",
    "techniques": ["similar_triangles"],
    "parts": [{
        "label": "a)", "answer_kind": "proof",
        "steps": [
            "Ta có $AE = AF$ (tính chất hai tiếp tuyến cắt nhau) và $IE = IF$ nên $AI$ là đường trung trực của "
            "$EF$. Do đó trung điểm $J$ của $EF$ nằm trên đoạn $AI$ và $EJ \\perp AI$.",
            "$\\triangle AEI$ vuông tại $E$ ($AE$ là tiếp tuyến của $(I)$) có đường cao $EJ$ nên $IE^2 = IJ.IA$. "
            "Mà $IE = ID$ nên $ID^2 = IJ.IA$.",
            "Từ $ID^2 = IJ.IA$ suy ra $\\frac{IJ}{ID} = \\frac{ID}{IA}$. Xét $\\triangle IJD$ và $\\triangle IDA$ "
            "có $\\frac{IJ}{ID} = \\frac{ID}{IA}$ và góc $I$ chung. Vậy $\\triangle IJD \\backsim \\triangle IDA$ "
            "(c.g.c).",
        ],
        "final_answer_latex": "Vậy $ID^2 = IJ.IA$ và $\\triangle IJD \\backsim \\triangle IDA$.",
        "machine_answer": {"value": None, "solutions": None, "point": None},
    }],
}


async def test_valid_related_proof_remains_usable() -> None:
    run = CAPTURED["runs"][1]
    formal = Formalization.model_validate({**run["formalization"], "parts": run["formalization"]["parts"][:1]})
    solution = ModelSolution.model_validate(VALID_PART_A)
    verdicts, evidence, status = await verify_solution(formal, solution, run_check)
    assert status == "PARTIALLY_VERIFIED"
    clean = Critique(verdict="correct", issues=[], confidence=0.9)
    decision = acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence,
                                 critique=clean, reviewed_digest=digest(solution), defects=[])
    assert decision.accepted and decision.examiner == "reviewed"
    # the same text with one justified gap reported is withheld: acceptance still acts on every blocking finding
    gap = Critique(verdict="has_issues", confidence=0.8, issues=[CriticIssue(
        part="a)", step=3, severity="gap", explanation_vi="Chưa nêu vì sao góc I chung.")])
    assert acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence, critique=gap,
                             reviewed_digest=digest(solution), defects=[]).withheld
