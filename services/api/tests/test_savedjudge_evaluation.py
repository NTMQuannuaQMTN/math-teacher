"""The judging-only saved-output runner (scripts/savedjudge_evaluation.py): panel, G8 preflight checks, schedule,
cap, and that it never reads references. No provider."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

import pytest

import scripts.savedjudge_evaluation as sj
from app.solvers.schemas import ModelSolution
from app.verification import equality_claims as eq
from scripts.freshcc_evaluation import sha256
from scripts.frozen_offon_evaluation import schedule

API = Path(__file__).resolve().parents[1]
G8 = json.loads((API / "tests/fixtures/provenance_2026_12_01/g8_captured.json").read_text(encoding="utf-8"))


def test_the_g8_preflight_check_accepts_the_candidates_notes_and_rejects_losses() -> None:
    notes = eq.examiner_notes(eq.analyse(G8["problem_text"], ModelSolution.model_validate(G8["solution"])))
    assert sj.g8_checks(notes) == []
    assert sj.g8_checks(notes[:3])  # a lost failed-link finding
    stripped = [n.split(" Phạm vi:")[0] for n in notes]  # the endpoint statements removed
    assert any("true endpoint statement missing" in p for p in sj.g8_checks(stripped))


def test_the_schedule_has_28_invocations_balanced_and_flipped() -> None:
    plan = schedule(sorted(sj.PANEL), sj.SEED)
    assert len(plan) == 28 == sj.MAX_INVOCATIONS and [e["rep"] for e in plan] == [1] * 14 + [2] * 14
    first1 = {plan[i]["item"]: plan[i]["arm"] for i in range(0, 14, 2)}
    first2 = {plan[i]["item"]: plan[i]["arm"] for i in range(14, 28, 2)}
    assert abs(sum(a == "OFF" for a in first1.values()) - sum(a == "ON" for a in first1.values())) <= 1
    assert all(first1[k] != first2[k] for k in sj.PANEL)


def test_the_session_cap_is_frozen(tmp_path: Path) -> None:
    session = tmp_path / "session.json"
    assert sj.read_session(session)["cap_sgd"] == "0.40"
    session.write_text(json.dumps({"cap_sgd": "1.00", "judgments": [], "generation_runs": []}))
    with pytest.raises(SystemExit):
        sj.read_session(session)


@pytest.mark.usefixtures("tracked_runner_config")
async def test_judge_refuses_offline(tmp_path: Path) -> None:
    frozen = tmp_path / "frozen.json"
    assert sj.freeze(argparse.Namespace(inputs=[], out=frozen)) == 0
    lessons = tmp_path / "lessons.json"
    lessons.write_text(json.dumps({"items": []}))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"lessons_sha256": sha256(lessons.read_text()), "preflight_problems": [],
                                    "frozen_sha256": sha256(frozen.read_bytes()), "schedule": [], "cap_sgd": "0.40"}))
    with pytest.raises(SystemExit, match="isolation"):
        await sj.judge(argparse.Namespace(frozen=frozen, lessons=lessons, manifest=manifest,
                                          session=tmp_path / "s.json", out=tmp_path / "r.json"))
    assert not (tmp_path / "s.json").exists()


def test_the_runner_never_reads_references_or_assessments() -> None:
    tree = ast.parse((API / "scripts" / "savedjudge_evaluation.py").read_text(encoding="utf-8"))
    tree.body = tree.body[1:]
    text = " ".join([n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                    + [n.id for n in ast.walk(tree) if isinstance(n, ast.Name)])
    for word in ("references", "assessments", "ground_truth", "reference_answer", "required_findings", "protocol"):
        assert word not in text, word
