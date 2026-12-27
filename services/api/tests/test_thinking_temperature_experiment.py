"""EXPERIMENT tooling for the 2026-11-29 thinking-temperature comparison, fully offline.

- scripts/diagnose_solve.py --thinking-temperature: only reasoning-ON rounds change; plain and repair rounds keep the
  solver's temperature; the catalogue's own floor (0.6 for the shipped reasoning model) cannot raise arm A; the loaded
  catalogue and config file are not modified; the summary records what was actually sent and fingerprints that let
  two arms be compared.
- scripts/thinking_temperature_experiment.py: frozen order, no skipped/repeated/reordered runs, test items refused,
  incomplete or mismatched pairs never reported as paired.
- scripts/evaluate.py: test items exposed during development are left out of held-out runs; the split file itself is
  unchanged.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

from app.container import Container
from tests.conftest import ScriptedProvider
from tests.test_diagnostics_evidence import _patch_script, script_rich_scenario

API_DIR = Path(__file__).resolve().parents[1]
ROOT = API_DIR.parents[1]
CONFIG = API_DIR / "config" / "models.json"


def _load(name: str, path: Path) -> Any:
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


experiment = _load("thinking_temperature_experiment", API_DIR / "scripts" / "thinking_temperature_experiment.py")


# --- 1. the per-run override in diagnose_solve.py ----------------------------------------------------------------

async def _run_arm(diagnose_solve: Any, provider: ScriptedProvider, tmp_path: Path, arm: str,
                   temperature: float) -> tuple[dict[str, Any], list[Any]]:
    provider.requests.clear()
    script_rich_scenario(provider)
    args = diagnose_solve.parse_args(["--item", "hcm-2025-thuong/2b", "--live", "--out-dir", str(tmp_path / arm),
                                      "--session", str(tmp_path / f"{arm}.json"),
                                      "--thinking-temperature", str(temperature)])
    out, summary = await diagnose_solve.diagnose(args)
    summary = json.loads(diagnose_solve.write_summary(out, summary).read_text(encoding="utf-8"))
    return summary, list(provider.requests)


async def test_arms_differ_only_in_the_temperature_of_reasoning_rounds(
        container: Container, provider: ScriptedProvider, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    diagnose_solve = _patch_script(monkeypatch, container)
    assert container.gateway is not None
    # As shipped: the reasoning model carries its own 0.6 floor. Arm A must still send 0.2.
    shipped = container.gateway.catalog.model_copy(update={"models": [
        m.model_copy(update={"thinking_min_temperature": 0.6}) if m.id == "reason-test" else m
        for m in container.gateway.catalog.models]})
    config_before = CONFIG.read_bytes() if CONFIG.exists() else None

    container.gateway.catalog = shipped
    summary_a, requests_a = await _run_arm(diagnose_solve, provider, tmp_path, "A", 0.2)
    assert shipped.spec("reason-test").thinking_min_temperature == 0.6  # the loaded catalogue was copied, not changed
    container.gateway.catalog = shipped
    summary_b, requests_b = await _run_arm(diagnose_solve, provider, tmp_path, "B", 0.6)

    thinking_a = [r.temperature for r in requests_a if r.thinking is True]
    thinking_b = [r.temperature for r in requests_b if r.thinking is True]
    assert thinking_a and set(thinking_a) == {0.2} and set(thinking_b) == {0.6}
    # Every other request (formalize, plain solve, JSON repair, examiner, editor, hints) is the same in both arms.
    other = [(r.model, r.thinking, r.temperature, r.max_tokens) for r in requests_a if r.thinking is not True]
    assert other == [(r.model, r.thinking, r.temperature, r.max_tokens) for r in requests_b if r.thinking is not True]
    assert any(r.thinking is False and r.temperature == 0.2 for r in requests_a)  # the repair after a reasoning round

    for summary, value in ((summary_a, 0.2), (summary_b, 0.6)):
        assert summary["thinking_temperature_override"] == {
            "requested": value, "models": ["reason-test"], "catalogue_value_replaced": {"reason-test": 0.6}}
        sent = summary["sent_temperatures"]
        assert sent["matches_request"] is True and set(sent["thinking_temperatures"]) == {value}
        assert len(sent["thinking_rounds"]) == len(thinking_a)
        assert all(r["finish_reason"] and r["completion_tokens"] is not None for r in sent["thinking_rounds"])
        assert "text" not in json.dumps(sent["thinking_rounds"])  # metadata only, no content
    fa, fb = summary_a["config_fingerprint"], summary_b["config_fingerprint"]
    assert fa["catalogue_sha256"] != fb["catalogue_sha256"]
    for key in ("catalogue_sha256_without_thinking_temperature", "settings_sha256", "app_code_sha256"):
        assert fa[key] == fb[key]
    assert summary_a["input_sha256"] == summary_b["input_sha256"]
    session_a = json.loads((tmp_path / "A.json").read_text(encoding="utf-8"))
    assert session_a["runs"][0]["thinking_temperature"] == 0.2
    assert (CONFIG.read_bytes() if CONFIG.exists() else None) == config_before


def test_the_override_is_a_floor_and_cannot_go_below_the_solver() -> None:
    sys.path.insert(0, str(API_DIR / "scripts"))
    import diagnose_solve

    from tests.conftest import make_catalog
    catalog = make_catalog()
    same, none = diagnose_solve.with_thinking_temperature(catalog, None)
    assert same is catalog and none is None
    with pytest.raises(SystemExit, match=r"between 0\.2 and 2"):
        diagnose_solve.with_thinking_temperature(catalog, 0.1)
    copy, record = diagnose_solve.with_thinking_temperature(catalog, 0.6)
    assert copy.spec("reason-test").thinking_min_temperature == 0.6 and record["models"] == ["reason-test"]
    assert catalog.spec("reason-test").thinking_min_temperature is None
    assert copy.spec("fast-test") == catalog.spec("fast-test")  # other models untouched


def test_round_temperatures_flag_a_mismatch(tmp_path: Path) -> None:
    sys.path.insert(0, str(API_DIR / "scripts"))
    import diagnose_solve

    lines = [
        {"kind": "structured_call", "event": "start", "id": "c1", "purpose": "solve", "model": "m", "temperature": 0.2},
        {"kind": "format_round", "event": "start", "id": "r1", "parent_id": "c1", "round": 0, "thinking": True,
         "temperature": 0.6, "max_tokens": 24000},
        {"kind": "format_round", "event": "end", "id": "r1", "outcome": "truncated", "finish_reason": "length",
         "completion_tokens": 24000, "returned_content": {"available": True, "text": "", "chars_total": 0}},
    ]
    path = tmp_path / "evidence.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    sent = diagnose_solve.round_temperatures(path, 0.2)
    assert sent["matches_request"] is False and sent["thinking_temperatures"] == [0.6]
    (row,) = sent["thinking_rounds"]
    assert row["hit_output_limit"] is True and row["answer_chars"] == 0 and row["caller_temperature"] == 0.2


# --- 2. the experiment driver ------------------------------------------------------------------------------------

def test_the_order_is_frozen_and_counterbalanced() -> None:
    order = [(e["item"], e["arm"], e["thinking_temperature"]) for e in experiment.schedule()]
    assert order == [("hcm-2025-chuyen/3a", "A", 0.2), ("hcm-2025-chuyen/3a", "B", 0.6),
                     ("haiphong-2025-chuyen-dubi/5a", "B", 0.6), ("haiphong-2025-chuyen-dubi/5a", "A", 0.2),
                     ("hanoi-2025-chuyen/III.1b", "A", 0.2), ("hanoi-2025-chuyen/III.1b", "B", 0.6)]
    assert experiment.MAX_RUNS == 6 and experiment.SESSION_CAP_SGD == "1.50"


def test_next_run_follows_the_manifest_and_refuses_a_diverged_session() -> None:
    manifest = {"order": experiment.schedule()}
    assert experiment.next_entry(manifest, None)["position"] == 1
    done = [{"run_id": f"r{e['position']}", "item": e["item"], "thinking_temperature": e["thinking_temperature"],
             "outcome": "failed"} for e in manifest["order"][:3]]
    assert experiment.next_entry(manifest, {"runs": done})["position"] == 4  # a failed run still counts
    swapped = [*done[:2], {**done[2], "thinking_temperature": 0.2}]
    with pytest.raises(SystemExit, match="does not match manifest position 3"):
        experiment.next_entry(manifest, {"runs": swapped})
    full = [{"item": e["item"], "thinking_temperature": e["thinking_temperature"]} for e in manifest["order"]]
    assert experiment.next_entry(manifest, {"runs": full}) is None


def test_freeze_refuses_a_test_item(tmp_path: Path) -> None:
    bench, splits = tmp_path / "bench.jsonl", tmp_path / "splits.json"
    bench.write_text("".join(json.dumps({"id": i, "problem_text": "x", "topic": "t"}) + "\n"
                             for i, _ in experiment.DESIGN), encoding="utf-8")
    sides = {i: "dev" for i, _ in experiment.DESIGN}
    splits.write_text(json.dumps({"items": sides}), encoding="utf-8")
    manifest = experiment.freeze(bench, splits)
    assert [e["input_sha256"] for e in manifest["items"]] == [hashlib.sha256(b"x").hexdigest()] * 3
    sides[experiment.DESIGN[1][0]] = "test"
    splits.write_text(json.dumps({"items": sides}), encoding="utf-8")
    with pytest.raises(SystemExit, match="test split: stopped"):
        experiment.freeze(bench, splits)


def _metrics(item: str, temperature: float, **over: Any) -> dict[str, Any]:
    fp = {"catalogue_sha256_without_thinking_temperature": "c", "settings_sha256": "s", "app_code_sha256": "a"}
    return {"run_id": f"{item}-{temperature}", "item": item, "requested_thinking_temperature": temperature,
            "temperatures_match": True, "input_sha256": "i", "config_fingerprint": fp, **over}


def test_only_complete_matching_pairs_are_paired() -> None:
    manifest = {"items": [{"id": "x"}, {"id": "y"}, {"id": "z"}, {"id": "w"}]}
    rows = {r["item"]: r for r in experiment.paired(manifest, [
        _metrics("x", 0.2), _metrics("x", 0.6),
        _metrics("y", 0.2),
        _metrics("z", 0.2), _metrics("z", 0.6, temperatures_match=False),
        _metrics("w", 0.2), _metrics("w", 0.6, config_fingerprint={"app_code_sha256": "other"})])}
    assert rows["x"]["complete_pair"] is True
    assert rows["y"]["complete_pair"] is False and rows["y"]["problems"] == ["missing arm"]
    assert rows["z"]["complete_pair"] is False and "sent temperature differs" in rows["z"]["problems"][0]
    assert rows["w"]["complete_pair"] is False and "app_code_sha256 differs" in rows["w"]["problems"]


def test_run_metrics_count_cap_hits_and_plain_fallbacks(tmp_path: Path) -> None:
    evidence = tmp_path / "evidence.jsonl"
    evidence.write_text("\n".join(json.dumps(r) for r in [
        {"kind": "solve_attempt", "event": "start", "thinking": True},
        {"kind": "solve_attempt", "event": "start", "thinking": False},
        {"kind": "solve_attempt", "event": "start", "thinking": False},
        {"kind": "ledger_rows", "event": "point", "rows": [{"prompt_tokens": 10, "completion_tokens": 24000},
                                                            {"prompt_tokens": 5, "completion_tokens": 7}]}]) + "\n")
    thinking = {"thinking": True, "outcome": "truncated", "hit_output_limit": True, "purpose": "solve",
                "completion_tokens": 24000, "max_tokens": 24000, "answer_chars": 0}
    summary = {"run_id": "r", "item": "x", "thinking_temperature_override": {"requested": 0.6},
               "sent_temperatures": {"thinking_rounds": [thinking], "thinking_temperatures": [0.6],
                                     "matches_request": True,
                                     "rounds": [thinking, {"purpose": "solve", "is_repair": True,
                                                           "outcome": "valid"}]}}
    m = experiment.run_metrics(summary, evidence)
    assert (m["thinking_calls"], m["thinking_usable"], m["thinking_at_cap_no_answer"]) == (1, 0, 1)
    assert (m["solve_attempts"], m["plain_attempts"], m["format_repairs"]) == (3, 2, 1)
    assert (m["tokens_prompt"], m["tokens_completion"]) == (15, 24007)


# --- 3. evaluation provenance ------------------------------------------------------------------------------------

def test_exposed_test_items_are_left_out_of_held_out_runs(capsys: pytest.CaptureFixture[str]) -> None:
    evaluate = sys.modules.get("evaluate_script") or _load("evaluate_script", API_DIR / "scripts" / "evaluate.py")
    assert "ptnk-2026-chuyen/4" in evaluate.exposed_items()
    split = json.loads((ROOT / "benchmarks" / "splits" / "v1.json").read_text(encoding="utf-8"))
    assert split["items"]["ptnk-2026-chuyen/4"] == "test"  # the recorded split is preserved, not rewritten
    args = argparse.Namespace(split="test", only_expected=False, per_topic=None)
    chosen = evaluate.select(args)
    assert "ptnk-2026-chuyen/4" not in chosen and "hanoi-2025-chuyen/V.2" in chosen
    assert "ptnk-2026-chuyen/3" not in chosen  # exposed 2026-12-27 by the gate-1 clarity fix
    assert "exposed during development" in capsys.readouterr().out
    dev = evaluate.select(argparse.Namespace(split="dev", only_expected=False, per_topic=None))
    assert "hcm-2025-chuyen/3a" in dev
