"""EXPERIMENT: paired comparison of reasoning effort, unspecified (field omitted) vs `medium`, on two dev items.

Run (from services/api). Nothing is called except by `run-next`, and each `run-next` starts at most ONE run:
  uv run python scripts/reasoning_effort_experiment.py freeze      # write the frozen manifest (no calls)
  uv run python scripts/reasoning_effort_experiment.py plan        # show the next run (no calls)
  uv run python scripts/reasoning_effort_experiment.py run-next    # one live run through diagnose_solve.py
  uv run python scripts/reasoning_effort_experiment.py report      # paired table from the evidence (no calls)

- Frozen order: geometry A, geometry B, number theory B, number theory A. The k-th session run must be the k-th
  manifest entry; nothing is skipped, repeated or reordered; every started run counts.
- A = `reasoning_effort` NOT sent (no option). B = `diagnose_solve.py --reasoning-effort medium`. Nothing else differs:
  no --thinking-temperature, so both arms use the catalogue's own temperatures.
- If a B run's reasoning round is rejected by the provider, no further run is started: the effort is reported as
  unsupported, never as a medium result.
- Session, allowance (SGD 1.50), run limit (4) and start threshold are diagnose_solve.py's own guard.
- Each run is wrapped in `caffeinate -dims`; the macOS power log of the run's interval is saved with its summary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thinking_temperature_experiment import battery, power_log, run_metrics

API_DIR = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
EXPOSURES = ROOT / "benchmarks" / "splits" / "v1-exposures.json"
MANIFEST = ROOT / "docs" / "math-agent" / "reasoning-effort-manifest.json"
WORK = API_DIR / "var" / "reasoning-effort-2026-11-29"
SESSION = WORK / "session.json"
OUT_DIR = WORK / "runs"

ARMS: dict[str, str | None] = {"A": None, "B": "medium"}
# Frozen design: (item, arm order).
DESIGN: list[tuple[str, str]] = [("hcm-2025-chuyen/3a", "AB"), ("haiphong-2025-chuyen-dubi/5a", "BA")]
SESSION_CAP_SGD = "1.50"
MAX_RUNS = 4


def schedule() -> list[dict[str, Any]]:
    return [{"position": i + 1, "item": item, "arm": arm, "reasoning_effort": ARMS[arm]}
            for i, (item, arm) in enumerate((item, arm) for item, order in DESIGN for arm in order)]


def freeze(bench: Path = BENCH, splits: Path = SPLITS, exposures: Path = EXPOSURES) -> dict[str, Any]:
    items = {d["id"]: d for d in (json.loads(line) for line in bench.read_text(encoding="utf-8").splitlines()
                                  if line.strip())}
    side = json.loads(splits.read_text(encoding="utf-8"))["items"]
    exposed = {e["item"] for e in json.loads(exposures.read_text(encoding="utf-8"))["exposures"]} \
        if exposures.exists() else set()
    entries = []
    for item_id, _ in DESIGN:
        item = items[item_id]
        if side.get(item_id) not in ("dev", "validation"):
            raise SystemExit(f"{item_id} is in the {side.get(item_id)} split: stopped (not substituted)")
        if item_id in exposed:
            raise SystemExit(f"{item_id} is recorded as exposed: stopped (not substituted)")
        entries.append({"id": item_id, "split": side[item_id], "topic": item.get("topic"), "kind": item.get("kind"),
                        "input_sha256": hashlib.sha256(item["problem_text"].encode()).hexdigest(),
                        "reference_answer": item.get("reference_answer"), "answer_status": item.get("answer_status"),
                        "transcription_status": item.get("transcription_status"),
                        "source_url": item.get("source_url"), "page": item.get("page")})
    return {"experiment": "reasoning-effort-unspecified-vs-medium",
            "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"), "arms": ARMS, "items": entries,
            "order": schedule(), "session_cap_sgd": SESSION_CAP_SGD, "max_runs": MAX_RUNS}


def next_entry(manifest: dict[str, Any], session: dict[str, Any] | None) -> dict[str, Any] | None:
    """The manifest entry the next run must be. Refuses a diverged session, and stops after a rejected effort."""
    runs = (session or {}).get("runs", [])
    order = manifest["order"]
    if len(runs) > len(order):
        raise SystemExit("session has more runs than the manifest")
    for run, entry in zip(runs, order, strict=False):
        if run.get("item") != entry["item"] or run.get("reasoning_effort") != entry["reasoning_effort"] \
                or run.get("thinking_temperature") is not None:
            raise SystemExit(f"session run {run.get('run_id')} does not match manifest position {entry['position']}")
        if run.get("effort_rejected"):
            raise SystemExit(f"run {run.get('run_id')}: the provider rejected reasoning_effort; experiment stopped")
    return order[len(runs)] if len(runs) < len(order) else None


def run_next(manifest: dict[str, Any]) -> int:
    session = json.loads(SESSION.read_text(encoding="utf-8")) if SESSION.exists() else None
    entry = next_entry(manifest, session)
    if entry is None:
        print("all manifest runs have been started; nothing to do")
        return 0
    started = datetime.now(UTC).isoformat(timespec="seconds")
    battery_before = battery()
    command = ["caffeinate", "-dims", sys.executable, str(API_DIR / "scripts" / "diagnose_solve.py"),
               "--item", entry["item"], "--live", "--session", str(SESSION), "--session-cap-sgd", SESSION_CAP_SGD,
               "--max-runs", str(MAX_RUNS), "--out-dir", str(OUT_DIR), "--max-text-chars", "200000"]
    if entry["reasoning_effort"] is not None:
        command += ["--reasoning-effort", entry["reasoning_effort"]]
    print(f"position {entry['position']}: {entry['item']} arm {entry['arm']} "
          f"(reasoning_effort {entry['reasoning_effort'] or 'unspecified'})", flush=True)
    code = subprocess.run(command, cwd=API_DIR, env=os.environ.copy()).returncode
    finished = datetime.now(UTC).isoformat(timespec="seconds")
    after = json.loads(SESSION.read_text(encoding="utf-8")) if SESSION.exists() else {"runs": []}
    new_run = len(after["runs"]) == len((session or {}).get("runs", [])) + 1
    run_id = after["runs"][-1]["run_id"] if new_run else None
    if new_run and code == 2:  # diagnose_solve.py: the provider rejected the requested effort
        after["runs"][-1]["effort_rejected"] = True
        SESSION.write_text(json.dumps(after, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    record = {"position": entry["position"], "run_id": run_id, "exit_code": code, "started_at": started,
              "finished_at": finished, "battery_before": battery_before, "battery_after": battery(),
              "power_log": power_log(started, finished)}
    target = (OUT_DIR / run_id / "power.json") if run_id else (WORK / f"position-{entry['position']}-power.json")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return code


def effort_metrics(summary: dict[str, Any], evidence_path: Path) -> dict[str, Any]:
    metrics: dict[str, Any] = run_metrics(summary, evidence_path)
    check = summary.get("effort_check") or {}
    metrics.update({"requested_reasoning_effort": (summary.get("reasoning_effort_override") or {}).get("requested"),
                    "effort_check": check,
                    "thinking_detail": [{**d, "reasoning_effort": r.get("reasoning_effort")} for d, r in zip(
                        metrics["thinking_detail"], (summary.get("sent_temperatures") or {}).get("thinking_rounds", []),
                        strict=False)]})
    return metrics


def paired(manifest: dict[str, Any], metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per item; complete only when both arms ran, sent what they requested, and match in every fingerprint."""
    rows = []
    for item in manifest["items"]:
        a = next((m for m in metrics if m["item"] == item["id"] and m["requested_reasoning_effort"] is None), None)
        b = next((m for m in metrics if m["item"] == item["id"] and m["requested_reasoning_effort"] == "medium"), None)
        problems = []
        if a is None or b is None:
            problems.append("missing arm")
        else:
            if a["effort_check"].get("thinking_rounds_sent") and any(a["effort_check"]["thinking_rounds_sent"]):
                problems.append(f"{a['run_id']}: arm A sent an effort")
            if not b["effort_check"].get("valid_for_requested_effort"):
                problems.append(f"{b['run_id']}: medium was not sent on every reasoning round, or was rejected")
            for m in (a, b):
                if m["effort_check"].get("non_thinking_rounds_with_effort"):
                    problems.append(f"{m['run_id']}: effort sent on a non-reasoning round")
            if a["input_sha256"] != b["input_sha256"]:
                problems.append("input differs")
            fa, fb = a.get("config_fingerprint") or {}, b.get("config_fingerprint") or {}
            for key in ("catalogue_sha256_without_experiment_fields", "settings_sha256", "app_code_sha256"):
                if fa.get(key) != fb.get(key):
                    problems.append(f"{key} differs")
            if a.get("other_round_temperatures") != b.get("other_round_temperatures") \
                    or set(a.get("sent_thinking_temperatures") or []) != set(b.get("sent_thinking_temperatures") or []):
                problems.append("temperatures differ")
        rows.append({"item": item["id"], "A": a, "B": b, "complete_pair": not problems, "problems": problems})
    return rows


def report(manifest: dict[str, Any]) -> dict[str, Any]:
    metrics = []
    for summary_path in sorted(OUT_DIR.glob("*/summary.json")):
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        metrics.append(effort_metrics(summary, summary_path.parent / "evidence.jsonl"))
    return {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "runs": metrics,
            "pairs": paired(manifest, metrics)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("command", choices=["freeze", "plan", "run-next", "report"])
    args = parser.parse_args(argv)
    if args.command == "freeze":
        if MANIFEST.exists():
            raise SystemExit(f"{MANIFEST} already frozen")
        MANIFEST.write_text(json.dumps(freeze(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(MANIFEST.read_text(encoding="utf-8"))
        return 0
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if args.command == "plan":
        session = json.loads(SESSION.read_text(encoding="utf-8")) if SESSION.exists() else None
        print(json.dumps(next_entry(manifest, session), indent=1))
        return 0
    if args.command == "run-next":
        return run_next(manifest)
    out = WORK / "artifacts" / "comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.write_text(json.dumps(report(manifest), ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
