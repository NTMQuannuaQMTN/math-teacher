"""Release gate (solvers.release_gate): preview solving opens only for the exact code, settings and models a passed,
teacher-reviewed held-out evaluation measured. No database."""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import pytest

from app.config import Settings
from app.solvers import release_gate
from app.solvers.release_gate import Bar, bar_failures
from app.solvers.schemas import PIPELINE_VERSION
from tests.conftest import make_catalog

MET = {"items": 23, "provider_failure_rate": 0.0, "wrong_verified": 0, "wrong_lessons": 0,
       "exact_answer_rate": 0.62, "step_correct_rate": 0.95, "p50_seconds": 180.0, "p90_seconds": 600.0,
       "mean_cost_sgd": 0.09}


def settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, deployment_profile="free-preview", preview_solving_enabled=True, **overrides)


def passing_record(s: Settings, **overrides: Any) -> dict[str, Any]:
    record: dict[str, Any] = {
        "version": 1, "passed": True, "fingerprint": release_gate.fingerprint(), "pipeline_version": PIPELINE_VERSION,
        "settings": release_gate.solve_settings(s), "models": release_gate.solve_models(make_catalog()),
        "eval": {"run": "gate-1", "set": "preview-v1", "metrics": dict(MET)},
        "human_review": {"reviewer": "GV", "reviewed_on": "2027-01-10", "lessons": 14}, "bar": asdict(Bar()),
    }
    return {**record, **overrides}


def test_a_matching_passed_evaluation_opens_the_gate() -> None:
    s = settings()
    assert release_gate.problems(s, make_catalog(), passing_record(s)) == []


@pytest.mark.parametrize(("change", "needle"), [
    ({"fingerprint": "0" * 64}, "solving code changed"),
    ({"pipeline_version": "solve-2026.01.1"}, "pipeline version"),
    ({"human_review": None}, "human review"),
    ({"human_review": {"reviewer": "GV", "reviewed_on": "2027-01-10"}}, "human review"),
    ({"eval": {"run": "", "metrics": MET}}, "no held-out evaluation"),
    ({"version": 2}, "version"),
    ({"bar": {**asdict(Bar()), "min_exact_answer_rate": 0.1}}, "bar differs"),
])
def test_each_mismatch_keeps_it_closed(change: dict[str, Any], needle: str) -> None:
    s = settings()
    found = release_gate.problems(s, make_catalog(), passing_record(s, **change))
    assert any(needle in p for p in found), found


def test_other_solve_settings_or_models_keep_it_closed() -> None:
    evaluated = settings()
    record = passing_record(evaluated)
    assert any("SOLVE_MAX_REVISIONS" in p for p in release_gate.problems(settings(solve_max_revisions=1),
                                                                         make_catalog(), record))
    other = make_catalog()
    other.routing["reasoning"] = other.routing["fast"]  # a different model on the reasoning tier
    assert any("tier 'reasoning'" in p for p in release_gate.problems(evaluated, other, record))
    assert any("no model catalogue" in p for p in release_gate.problems(evaluated, None, record))


def test_a_stored_passed_flag_is_not_trusted_the_metrics_are_rechecked() -> None:
    s = settings()
    record = passing_record(s, eval={"run": "gate-1", "metrics": {**MET, "wrong_verified": 1}})
    assert record["passed"] is True
    assert any("wrong_verified" in p for p in release_gate.problems(s, make_catalog(), record))


def test_bar_failures_name_every_miss_and_unmeasured_metric() -> None:
    assert bar_failures(Bar(), MET) == []
    missed = bar_failures(Bar(), {**MET, "exact_answer_rate": 0.4, "p90_seconds": 951.0, "step_correct_rate": None})
    assert [m.split(":")[0] for m in missed] == ["exact_answer_rate", "step_correct_rate", "p90_seconds"]
    assert "not measured" in missed[1]
    assert bar_failures(replace(Bar(), max_wrong_lessons=0), {**MET, "wrong_lessons": 1})


def test_fingerprint_covers_every_solving_source_and_ignores_the_gate_file(tmp_path: Path) -> None:
    for rel in ("agents/a.py", "solvers/prompts.py", "curriculum/policy_v1.json", "tutoring/hints.py"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text("x = 1\n")
    (tmp_path / "solvers" / "__pycache__").mkdir()
    (tmp_path / "solvers" / "__pycache__" / "prompts.pyc").write_bytes(b"\0")
    (tmp_path / "tutoring" / "service.py").write_text("unrelated\n")
    first = release_gate.fingerprint(tmp_path)
    release_gate.fingerprint.cache_clear()
    (tmp_path / "solvers" / "release_gate.json").write_text("{}")
    (tmp_path / "tutoring" / "service.py").write_text("changed, but not part of solving\n")
    assert release_gate.fingerprint(tmp_path) == first
    release_gate.fingerprint.cache_clear()
    (tmp_path / "curriculum" / "policy_v1.json").write_text("x = 2\n")
    assert release_gate.fingerprint(tmp_path) != first
    release_gate.fingerprint.cache_clear()


def test_solving_closed_only_in_the_preview() -> None:
    assert release_gate.solving_closed(Settings(_env_file=None), None) == []  # other profiles never consult it
    off = Settings(_env_file=None, deployment_profile="free-preview")
    assert release_gate.solving_closed(off, None) == ["PREVIEW_SOLVING_ENABLED is not true"]


def test_the_committed_record_carries_the_code_bar_and_a_closed_record_is_closed() -> None:
    record = release_gate.read_record()
    assert record is not None and record["version"] == release_gate.RECORD_VERSION
    assert Bar.from_record(record["bar"]) == Bar()
    if not record["passed"]:
        assert release_gate.problems(settings(), make_catalog(), record)
    json.dumps(record)  # plain JSON, shipped in the image next to the code
