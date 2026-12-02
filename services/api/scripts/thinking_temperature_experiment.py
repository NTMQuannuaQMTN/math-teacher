"""EXPERIMENT: paired comparison of the thinking-round temperature (0.2 vs 0.6) on three frozen dev items.

Run (from services/api). Nothing is called except by `run-next`, and each `run-next` starts at most ONE run:
  uv run python scripts/thinking_temperature_experiment.py freeze        # write the frozen manifest (no calls)
  uv run python scripts/thinking_temperature_experiment.py plan          # show the next run (no calls)
  uv run python scripts/thinking_temperature_experiment.py run-next      # one live run through diagnose_solve.py
  uv run python scripts/thinking_temperature_experiment.py report        # paired table from the evidence (no calls)

- The order is frozen in the manifest (item 1: A then B; item 2: B then A; item 3: A then B). The k-th run of the
  session must be the k-th manifest entry: nothing is skipped, repeated or reordered, and a session whose runs do not
  match the manifest is refused. Every started run counts, failures and interruptions included.
- Arms differ ONLY in `diagnose_solve.py --thinking-temperature` (A = 0.2, B = 0.6). The session file, allowance
  (SGD 1.50), run limit (6) and start threshold are diagnose_solve.py's own guard; this script never raises them.
- Each run is wrapped in `caffeinate -dims` (prevents idle, display, disk and on-AC system sleep; it cannot prevent a
  lid-closed sleep on battery). The macOS power log for the run's interval is saved next to its summary, so actual
  sleeps are recorded, not assumed.
- Test-split items are refused when freezing (and again by diagnose_solve.py). References are evaluation data only:
  the solver receives the problem text and topic, nothing else.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

API_DIR = Path(__file__).resolve().parents[1]
ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
SPLITS = ROOT / "benchmarks" / "splits" / "v1.json"
MANIFEST = ROOT / "docs" / "math-agent" / "thinking-temperature-manifest.json"
WORK = API_DIR / "var" / "thinking-temp-2026-11-29"
SESSION = WORK / "session.json"
OUT_DIR = WORK / "runs"

ARMS = {"A": 0.2, "B": 0.6}
# Frozen design: (item, arm order). Changing this after the first run invalidates the experiment.
DESIGN: list[tuple[str, str]] = [("hcm-2025-chuyen/3a", "AB"), ("haiphong-2025-chuyen-dubi/5a", "BA"),
                                 ("hanoi-2025-chuyen/III.1b", "AB")]
SESSION_CAP_SGD = "1.50"
MAX_RUNS = 6


def schedule() -> list[dict[str, Any]]:
    return [{"position": i + 1, "item": item, "arm": arm, "thinking_temperature": ARMS[arm]}
            for i, (item, arm) in enumerate((item, arm) for item, order in DESIGN for arm in order)]


def freeze(bench: Path = BENCH, splits: Path = SPLITS) -> dict[str, Any]:
    import hashlib

    items = {d["id"]: d for d in (json.loads(line) for line in bench.read_text(encoding="utf-8").splitlines()
                                  if line.strip())}
    side = json.loads(splits.read_text(encoding="utf-8"))["items"]
    entries = []
    for item_id, _ in DESIGN:
        item = items[item_id]
        if side.get(item_id) not in ("dev", "validation"):
            raise SystemExit(f"{item_id} is in the {side.get(item_id)} split: stopped (not substituted)")
        entries.append({"id": item_id, "split": side[item_id], "topic": item.get("topic"), "kind": item.get("kind"),
                        "input_sha256": hashlib.sha256(item["problem_text"].encode()).hexdigest(),
                        "reference_answer": item.get("reference_answer"), "answer_status": item.get("answer_status"),
                        "transcription_status": item.get("transcription_status"),
                        "source_url": item.get("source_url"), "page": item.get("page")})
    return {"experiment": "thinking-temperature-0.2-vs-0.6",
            "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"), "arms": ARMS, "items": entries,
            "order": schedule(), "session_cap_sgd": SESSION_CAP_SGD, "max_runs": MAX_RUNS}


def next_entry(manifest: dict[str, Any], session: dict[str, Any] | None) -> dict[str, Any] | None:
    """The manifest entry the next run must be; refuses a session that has diverged from the manifest."""
    runs = (session or {}).get("runs", [])
    order = manifest["order"]
    for run, entry in zip(runs, order, strict=False):
        if run.get("item") != entry["item"] or run.get("thinking_temperature") != entry["thinking_temperature"]:
            raise SystemExit(f"session run {run.get('run_id')} does not match manifest position {entry['position']}")
    if len(runs) > len(order):
        raise SystemExit("session has more runs than the manifest")
    return order[len(runs)] if len(runs) < len(order) else None


def power_log(start: str, end: str) -> list[str]:
    """macOS power-management log lines between two UTC instants (sleep, wake, dark wake, assertions)."""
    try:
        text = subprocess.run(["pmset", "-g", "log"], capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return ["pmset unavailable"]
    lo, hi = datetime.fromisoformat(start), datetime.fromisoformat(end)
    kept = []
    for line in text.splitlines():
        match = re.match(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d [+-]\d{4})", line)
        if not match:
            continue
        at = datetime.strptime(match.group(1), "%Y-%m-%d %H:%M:%S %z")
        event = line[match.end():].split()[:1]  # the event-type column ("Assertions" lines are not sleeps)
        if lo <= at <= hi and event and event[0] in ("Sleep", "Wake", "DarkWake", "Maintenance") \
                and "Wake Requests" not in line:
            kept.append(line)
    return kept


def battery() -> str:
    try:
        out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return "unavailable"
    return " | ".join(line.strip() for line in out.splitlines() if line.strip())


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
               "--max-runs", str(MAX_RUNS), "--out-dir", str(OUT_DIR), "--max-text-chars", "200000",
               "--thinking-temperature", str(entry["thinking_temperature"])]
    print(f"position {entry['position']}: {entry['item']} arm {entry['arm']} "
          f"(thinking temperature {entry['thinking_temperature']})", flush=True)
    code = subprocess.run(command, cwd=API_DIR, env=os.environ.copy()).returncode
    finished = datetime.now(UTC).isoformat(timespec="seconds")
    after = json.loads(SESSION.read_text(encoding="utf-8")) if SESSION.exists() else {"runs": []}
    run_id = after["runs"][-1]["run_id"] if len(after["runs"]) == len((session or {}).get("runs", [])) + 1 else None
    record = {"position": entry["position"], "run_id": run_id, "exit_code": code, "started_at": started,
              "finished_at": finished, "battery_before": battery_before, "battery_after": battery(),
              "power_log": power_log(started, finished)}
    target = (OUT_DIR / run_id / "power.json") if run_id else (WORK / f"position-{entry['position']}-power.json")
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    target.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return code


# --- report (offline) -----------------------------------------------------------------------------------------------

def run_metrics(summary: dict[str, Any], evidence_path: Path) -> dict[str, Any]:
    """Counts for one run, from its summary and evidence. No content beyond what the summary already holds."""
    records = [json.loads(line) for line in evidence_path.read_text(encoding="utf-8").splitlines()] \
        if evidence_path.exists() else []
    attempts = [r for r in records if r.get("kind") == "solve_attempt" and r.get("event") == "start"]
    sent = summary.get("sent_temperatures") or {}
    thinking = sent.get("thinking_rounds", [])
    rounds = sent.get("rounds", [])
    solve_rounds = [r for r in rounds if r.get("purpose") in ("solve", "revise")]
    ledger: dict[str, Any] = next((r for r in records if r.get("kind") == "ledger_rows"), {"rows": []})
    tokens_in = sum(r.get("prompt_tokens") or 0 for r in ledger["rows"])
    tokens_out = sum(r.get("completion_tokens") or 0 for r in ledger["rows"])
    return {
        "run_id": summary.get("run_id"), "item": summary.get("item"),
        "requested_thinking_temperature": (summary.get("thinking_temperature_override") or {}).get("requested"),
        "sent_thinking_temperatures": sent.get("thinking_temperatures"),
        "other_round_temperatures": sent.get("other_round_temperatures"),
        "temperatures_match": sent.get("matches_request"),
        "thinking_calls": len(thinking),
        "thinking_usable": sum(r.get("outcome") == "valid" for r in thinking),
        "thinking_at_cap_no_answer": sum(bool(r.get("hit_output_limit")) and r.get("outcome") != "valid"
                                         for r in thinking),
        "thinking_provider_failed": sum(r.get("outcome") == "provider_failed" for r in thinking),
        "thinking_detail": [{k: r.get(k) for k in ("outcome", "finish_reason", "completion_tokens", "max_tokens",
                                                   "answer_chars", "elapsed_ms", "error_kind", "temperature")}
                            for r in thinking],
        "solve_attempts": len(attempts),
        "plain_attempts": sum(a.get("thinking") is False for a in attempts),
        "format_repairs": sum(bool(r.get("is_repair")) for r in rounds),
        "solve_rounds_invalid": sum(r.get("outcome") in ("schema_invalid", "truncated") for r in solve_rounds),
        "state": summary.get("state"), "status": summary.get("status"),
        "acceptance": summary.get("acceptance"),
        "final_answer_latex": summary.get("final_answer_latex"), "reference_answer": summary.get("reference_answer"),
        "elapsed_seconds": summary.get("elapsed_seconds"), "provider_calls": summary.get("ledger_calls"),
        "tokens_prompt": tokens_in, "tokens_completion": tokens_out,
        "ledger_charged_sgd": summary.get("ledger_charged_sgd"),
        "ledger_open_reservations": summary.get("ledger_open_reservations"),
        "run_error": summary.get("run_error"),
        "input_sha256": summary.get("input_sha256"), "config_fingerprint": summary.get("config_fingerprint"),
    }


def paired(manifest: dict[str, Any], metrics: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per item; a pair is complete only when both arms ran with matching temperatures and fingerprints."""
    rows = []
    for item in manifest["items"]:
        arms = {m["requested_thinking_temperature"]: m for m in metrics if m["item"] == item["id"]}
        a, b = arms.get(ARMS["A"]), arms.get(ARMS["B"])
        problems = []
        if a is None or b is None:
            problems.append("missing arm")
        else:
            for m in (a, b):
                if m["temperatures_match"] is False:
                    problems.append(f"{m['run_id']}: sent temperature differs from request")
            if a["input_sha256"] != b["input_sha256"]:
                problems.append("input differs")
            fa, fb = a.get("config_fingerprint") or {}, b.get("config_fingerprint") or {}
            for key in ("catalogue_sha256_without_thinking_temperature", "settings_sha256", "app_code_sha256"):
                if fa.get(key) != fb.get(key):
                    problems.append(f"{key} differs")
        rows.append({"item": item["id"], "A": a, "B": b, "complete_pair": not problems, "problems": problems})
    return rows


def report(manifest: dict[str, Any]) -> dict[str, Any]:
    metrics = []
    for summary_path in sorted(OUT_DIR.glob("*/summary.json")):
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        metrics.append(run_metrics(summary, summary_path.parent / "evidence.jsonl"))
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
    result = report(manifest)
    out = WORK / "artifacts" / "comparison.json"
    out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
