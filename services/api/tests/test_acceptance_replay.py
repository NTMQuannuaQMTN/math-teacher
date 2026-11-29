"""The acceptance policy on the 12 captured runs of the 2026-11-28 four-topic evaluation (tests/replay.py).

Each run is replayed offline with the replies SoCLaaS actually returned, through the real gateway, orchestrator, tool
checks, examiner rounds, editor and hint stage, then stored (solve_job.stored_solution) and shown to a student
(api serialize). Expected decisions:

- hcm-2025-chuyen/3a (#7): the returned proof carried examiner errors at steps 2 and 3 → withheld (proof).
- haiphong-2025-chuyen/5b (#12): the returned answer (8; the reference is 10) carried an examiner gap at step 17 →
  withheld (both: the answer is not established by any tool).
- khtn-2025-vong2/III.1 (#11): the solver declined → not solved, unchanged.
- the other 9: accepted with their tool labels and hints unchanged. This includes answers whose explanations the
  manual review found imperfect (#6 summary slip, #8 missing existence example, #10 unproved lemma): the examiner did
  not report them, and the policy acts only on reported findings.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text

from app.agents.critic import Critique
from app.agents.orchestrator import SolveInput, SolveOutcome
from app.api.v1.serialize import solution_out
from app.config import Settings
from app.container import build_container
from app.diagnostics.evidence import digest
from app.models import Base, Solution
from app.providers.gateway import extract_json
from app.solvers.schemas import Formalization, ModelSolution
from app.tools.sandbox import run_check
from app.verification import acceptance
from app.verification.verdict import verify_solution
from app.workers.solve_job import stored_solution
from tests.replay import ReplayProvider, load_run, replay_catalog, replay_orchestrator, replay_settings

EXPECTED: dict[int, tuple[str, str | None]] = {  # run -> (acceptance reason, unresolved)
    1: ("accepted", None), 2: ("accepted", None), 3: ("accepted", None), 4: ("accepted", None),
    5: ("accepted", None), 6: ("accepted", None), 7: ("blocking_findings", "proof"), 8: ("accepted", None),
    9: ("accepted", None), 10: ("accepted", None), 11: ("not_solved", None), 12: ("blocking_findings", "both"),
}


async def replay(settings: Settings, n: int, *, critique_override: str | None = None
                 ) -> tuple[dict[str, Any], SolveOutcome, ReplayProvider]:
    run = load_run(n)
    calls = run["calls"]
    if critique_override is not None:  # synthetic variant: every examiner reply replaced
        calls = [{**c, "content": critique_override} if c["schema"] == "critique" and c["outcome"] == "ok" else c
                 for c in calls]
    provider = ReplayProvider(calls)
    c = build_container(replay_settings(settings, run), provider=provider, catalog=replay_catalog())
    async with c.db.engine.begin() as conn:
        await conn.execute(text("TRUNCATE " + ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
                                + " RESTART IDENTITY CASCADE"))
    try:
        outcome = await replay_orchestrator(c).run_solve(SolveInput(run["problem_text"], [run["topic"]], None))
    finally:
        await c.aclose()
    return run, outcome, provider


def student_view(result: dict[str, Any], status: str, curriculum: str) -> dict[str, Any]:
    now = datetime.now(UTC)
    row = Solution(id=uuid.uuid4(), question_id=uuid.uuid4(), owner_id=uuid.uuid4(), question_version=1,
                   status="done", verification_status=status, curriculum_status=curriculum, topics=["algebra"],
                   result=result, attempts=1, cost_sgd=Decimal(0), from_cache=False, policy_version="p",
                   pipeline_version="v", created_at=now, updated_at=now)
    return solution_out(row, 1, hints_revealed=10, revealed=True, can_reveal=True).model_dump(mode="json")


@pytest.mark.parametrize("n", sorted(EXPECTED))
async def test_captured_run_under_the_acceptance_policy(settings: Settings, n: int) -> None:
    run, outcome, provider = await replay(settings, n)
    assert outcome.best is not None
    assert outcome.best.status == run["live"]["status"]  # the replay reproduces the live run
    decision = outcome.acceptance
    assert decision is not None and (decision.reason, decision.unresolved) == EXPECTED[n]

    result, status, curriculum, _ = stored_solution(outcome)
    view = student_view(result, status, curriculum)
    if decision.withheld:
        assert outcome.hints == [] and provider.unused == ["hints"]  # no hints from a flawed attempt
        assert status == "UNSOLVED" and result["withheld_attempt"]["solution"]["solved"] is True
        assert decision.findings and decision.attempt_status == run["live"]["status"]
        assert view["acceptance"] == "withheld" and view["parts"] == [] and view["hints_total"] == 0
        assert view["solved"] is False and view["verification_status"] == "UNSOLVED"
        assert ("Chứng minh" in view["unsolved_reason_vi"]) == (EXPECTED[n][1] == "proof")
    elif decision.accepted:
        assert outcome.hints and provider.unused == []  # unchanged: the same calls as live, hints included
        assert status == run["live"]["status"] and view["verification_status"] == status
        assert view["acceptance"] == "accepted" and view["parts"] and view["hints_total"] == len(outcome.hints)
        assert decision.examiner == "reviewed"  # the examiner read exactly the text that is shown
    else:
        assert view["acceptance"] == "not_solved" and view["parts"] == []

    write_record({"n": n, "item": run["item"], "status": outcome.best.status, "stored_status": status,
                  **decision.record(), "hints": len(outcome.hints), "unused_calls": provider.unused})


def write_record(row: dict[str, Any]) -> None:
    """For the report: ACCEPTANCE_REPLAY_RECORD=path appends one JSON line per replayed run."""
    record = os.environ.get("ACCEPTANCE_REPLAY_RECORD")
    if record:
        with Path(record).open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


async def test_the_5b_limit_without_the_examiner_finding() -> None:
    """SYNTHETIC variant of captured run #12 (haiphong-2025-chuyen/5b): the captured formalization and the captured
    returned solution (answer 8; the reference is 10), checked by the real tools, with the examiner's verdict
    replaced by "correct, no issues". The policy then accepts it as UNVERIFIED: no tool checks this answer and the
    policy cannot detect an error nobody reports. Recorded as a limitation, not hidden by a special case."""
    run = load_run(12)
    replies = [c for c in run["calls"] if c["outcome"] == "ok"]
    formal = Formalization.model_validate(extract_json(next(c for c in replies if c["schema"] == "formalization")
                                                       ["content"]))
    solution = ModelSolution.model_validate(extract_json(next(
        c for c in replies if c["schema"] == "solution" and '"solved": true' in c["content"])["content"]))
    verdicts, evidence, status = await verify_solution(formal, solution, run_check)
    clean = Critique(verdict="correct", issues=[], confidence=0.9)
    decision = acceptance.assess(solution=solution, status=status, verdicts=verdicts, evidence=evidence,
                                 critique=clean, reviewed_digest=digest(solution), defects=[])
    assert status == "UNVERIFIED" and solution.parts[0].machine_answer.value == "8"
    assert decision.accepted and decision.examiner == "reviewed"
