"""Resumable driver for the math-agent development plan (docs/math-agent/).

  uv run python scripts/math_agent.py status   # phase, steps, latest metrics
  uv run python scripts/math_agent.py next     # run the next approved step

State lives in docs/math-agent/state.json. A step is either:
- "eval": an evaluation run (scripts/evaluate.py with its args). Running it is idempotent: evaluate.py resumes the
  run and skips finished problems; when every problem is done the step is marked "done" with its metrics file.
- "dev": development work for a person or an agent session. `next` prints it and stops (nothing is run unattended).
Only steps with "approved": true are taken. The daily budget guard of evaluate.py applies to every run.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "docs" / "math-agent" / "state.json"
RESULTS = ROOT / "benchmarks" / "results"


def load() -> dict:
    return json.loads(STATE.read_text(encoding="utf-8"))


def save(state: dict) -> None:
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def eval_progress(step: dict) -> tuple[int, int]:
    run = step["args"][step["args"].index("--run") + 1]
    plan, out = RESULTS / f"eval-{run}.items.json", RESULTS / f"eval-{run}.jsonl"
    total = len(json.loads(plan.read_text(encoding="utf-8"))["ids"]) if plan.exists() else 0
    done = sum(1 for line in out.read_text(encoding="utf-8").splitlines() if line.strip()) if out.exists() else 0
    return done, total


def status() -> None:
    state = load()
    print(f"phase: {state['phase']}")
    for step in state["steps"]:
        extra = ""
        if step["kind"] == "eval":
            done, total = eval_progress(step)
            extra = f" ({done}/{total} problems)"
        flag = "" if step["approved"] else ", not approved"
        print(f"- [{step['status']}{flag}] {step['id']} ({step['kind']}){extra}: {step['description']}")


def next_step() -> int:
    state = load()
    step = next((s for s in state["steps"] if s["approved"] and s["status"] not in ("done", "dropped")), None)
    if step is None:
        print("No approved step left. Add or approve one in docs/math-agent/state.json.")
        return 0
    if step["kind"] == "dev":
        print(f"Next step is development work, not run unattended: {step['id']} — {step['description']}")
        return 0
    step["status"] = "running"
    save(state)
    code = subprocess.call([sys.executable, "-u", str(Path(__file__).parent / "evaluate.py"), *step["args"],
                            "--stop-at-sgd", state.get("eval_stop_at_sgd", "8.5")])
    done, total = eval_progress(step)
    state = load()
    for s in state["steps"]:
        if s["id"] == step["id"]:
            s["status"] = "done" if total and done >= total else "running"
            run = step["args"][step["args"].index("--run") + 1]
            s["metrics"] = f"benchmarks/results/eval-{run}.metrics.json"
    save(state)
    print(f"{step['id']}: {done}/{total} problems done")
    return code


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "status"
    sys.exit(next_step() if command == "next" else (status() or 0))
