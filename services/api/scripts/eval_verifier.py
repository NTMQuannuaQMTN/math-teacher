"""Measure the examiner (app/agents/critic.py) on the adversarial set: does it flag the planted errors, and does it
leave the clean controls alone? Deterministic layers are covered by tests/test_adversarial.py.

Run (from services/api; real SoCLaaS calls, ~SGD 0.01 each): uv run python scripts/eval_verifier.py [--repeat 2]
Results: benchmarks/results/verifier-<timestamp>.jsonl and a printed summary.
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.agents.critic import critique_solution
from app.config import get_settings
from app.container import build_container
from app.providers.gateway import CallContext
from app.solvers.schemas import ModelSolution

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "benchmarks" / "synthetic" / "adversarial_solutions.jsonl"
RESULTS = ROOT / "benchmarks" / "results"


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1, help="examiner runs per case (it is not deterministic)")
    args = parser.parse_args()
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines() if line.strip()]
    cases = [c for c in cases if "examiner_must_flag" in c["expect"]]
    c = build_container(get_settings())
    rows = []
    cost = Decimal(0)
    for case in cases:
        for run in range(args.repeat):
            result = await critique_solution(c.gateway, CallContext("critique", None, None), case["problem"],
                                             ModelSolution.model_validate(case["solution"]), timeout_seconds=300)
            if result is None:
                rows.append({"id": case["id"], "run": run, "available": False})
                print(f"{case['id']:<34} examiner unavailable", flush=True)
                continue
            cost += result.cost_sgd
            blocking = result.critique.blocking
            flagged = bool(blocking)
            expected = case["expect"]["examiner_must_flag"]
            rows.append({"id": case["id"], "run": run, "available": True, "error_type": case["error_type"],
                         "must_flag": expected, "flagged": flagged, "verdict": result.critique.verdict,
                         "issues": [i.model_dump() for i in result.critique.issues]})
            print(f"{case['id']:<34} must_flag={expected!s:<5} flagged={flagged!s:<5} "
                  f"{'OK' if flagged == expected else 'MISS' if expected else 'FALSE ALARM'}", flush=True)
    await c.aclose()
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"verifier-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    done = [r for r in rows if r["available"]]
    caught = sum(r["flagged"] for r in done if r["must_flag"])
    alarms = sum(r["flagged"] for r in done if not r["must_flag"])
    print(f"\nerrors caught {caught}/{sum(r['must_flag'] for r in done)} · false alarms on clean "
          f"{alarms}/{sum(not r['must_flag'] for r in done)} · unavailable {len(rows) - len(done)} · "
          f"SGD {cost} · {path}")


if __name__ == "__main__":
    asyncio.run(main())
