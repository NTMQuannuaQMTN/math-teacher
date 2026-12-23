"""Preview solving budget plan: how many solves fit in the monthly ceiling, and the limits that keep them there.

No model calls. Input: per-solve costs measured in live runs (benchmarks/results/solve-cost-observations-*.json) and
the free-preview limits in app/config.py.

  uv run python scripts/solve_cost_model.py                       # defaults: SGD 45/month, 300 users
  uv run python scripts/solve_cost_model.py --users 500 --ocr-pages-per-user 6

Model:
- Solving gets a daily allowance (SOLVING_DAILY_BUDGET_SGD). Admission counts every queued or running solve at its
  full per-question cap (QUESTION_BUDGET_SGD), so at most floor(allowance / cap) solves are ever in flight, and a day
  admits about allowance / typical-cost fresh solves (allowance / cap when every solve costs the cap).
- OCR shares the monthly ceiling (MONTHLY_BUDGET_SGD, hard stop for everything). OCR per page is taken from the
  2026-12-22 cost model (typical SGD 0.008722, reservation SGD 0.023092 per page).
- Cached answers (VERIFIED or PARTIALLY_VERIFIED and accepted, same text) cost nothing; they are not credited here.
- "Delivered" lessons: solves whose attempt was shown (acceptance = accepted) in the observations. The rate comes
  from a small sample of launch-check questions; the held-out gate run (scripts/preview_gate.py) replaces it.
"""

from __future__ import annotations

import argparse
import json
import math
from decimal import ROUND_FLOOR, Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
OBSERVATIONS = ROOT / "benchmarks" / "results" / "solve-cost-observations-2026-12.json"
OCR_TYPICAL_PER_PAGE_SGD = Decimal("0.008722")
OCR_RESERVATION_PER_PAGE_SGD = Decimal("0.023092")
DAYS = 30


def observed(path: Path, *, exclude_topics: frozenset[str] = frozenset({"geometry"})) -> dict[str, Any]:
    runs = [r for r in json.loads(path.read_text(encoding="utf-8"))["runs"] if r["topic"] not in exclude_topics]
    costs = sorted(Decimal(r["cost_sgd"]) for r in runs)
    seconds = sorted(float(r["seconds"]) for r in runs)
    if not costs:
        raise ValueError("no observations left after excluding topics")
    delivered = sum(1 for r in runs if r["acceptance"] == "accepted")

    def rank(values: list[float], q: float) -> float:
        return values[max(0, math.ceil(q * len(values)) - 1)]

    return {"runs": len(runs), "mean_cost_sgd": sum(costs, Decimal(0)) / len(costs), "max_cost_sgd": costs[-1],
            "p50_seconds": rank(seconds, 0.5), "p90_seconds": rank(seconds, 0.9), "max_seconds": seconds[-1],
            "delivered": delivered, "delivery_rate": Decimal(delivered) / len(runs)}


def plan(*, mean_cost: Decimal, delivery_rate: Decimal, monthly: Decimal, solving_daily: Decimal,
         question_cap: Decimal, solves_per_user_day: int, users: int, ocr_pages_per_user: int) -> dict[str, Any]:
    """The month under these limits, typical (observed mean cost) and worst case (every solve costs the cap)."""
    solving_month = solving_daily * DAYS
    ocr_typical = OCR_TYPICAL_PER_PAGE_SGD * users * ocr_pages_per_user
    ocr_worst = OCR_RESERVATION_PER_PAGE_SGD * users * ocr_pages_per_user
    # What solving can actually use: its own allowance, and never more than the monthly ceiling leaves after OCR.
    solving_typical = max(Decimal(0), min(solving_month, monthly - ocr_typical))
    solving_worst = max(Decimal(0), min(solving_month, monthly - ocr_worst))
    per_day_typical, per_day_worst = int(solving_daily // mean_cost), int(solving_daily // question_cap)
    # The daily allowance does not carry over: a month admits at most DAYS daily allowances.
    fresh_typical = min(per_day_typical * DAYS, int((solving_typical / mean_cost).to_integral_value(ROUND_FLOOR)))
    fresh_worst = min(per_day_worst * DAYS, int((solving_worst / question_cap).to_integral_value(ROUND_FLOOR)))
    return {
        "monthly_budget_sgd": str(monthly), "solving_daily_budget_sgd": str(solving_daily),
        "solving_month_allowance_sgd": str(solving_month),
        "question_budget_sgd": str(question_cap), "max_solves_in_flight": int(solving_daily // question_cap),
        "fresh_solves_per_day": {"typical": per_day_typical, "worst": per_day_worst},
        "ocr_month_sgd": {"typical": str(ocr_typical.quantize(Decimal("0.01"))),
                          "worst": str(ocr_worst.quantize(Decimal("0.01")))},
        "solving_month_sgd": {"typical": str(solving_typical.quantize(Decimal("0.01"))),
                              "worst": str(solving_worst.quantize(Decimal("0.01")))},
        "fresh_solves_per_month": {"typical": fresh_typical, "worst": fresh_worst},
        "delivered_lessons_per_month": {"typical": int(fresh_typical * delivery_rate),
                                        "worst": int(fresh_worst * delivery_rate)},
        "users": users, "fresh_solves_per_user_month": {"typical": round(fresh_typical / users, 2) if users else None,
                                                        "worst": round(fresh_worst / users, 2) if users else None},
        "per_user_daily_limit": solves_per_user_day,
        # Students who use their whole daily limit before the shared allowance runs out (typical costs).
        "users_at_limit_exhaust_day": math.ceil(per_day_typical / solves_per_user_day),
    }


def main(argv: list[str] | None = None) -> int:
    from app.config import (
        PREVIEW_MONTHLY_BUDGET_DEFAULT_SGD,
        PREVIEW_QUESTION_BUDGET_CEILING_SGD,
        PREVIEW_SOLVES_PER_DAY_DEFAULT,
        PREVIEW_SOLVING_DAILY_BUDGET_DEFAULT_SGD,
    )

    parser = argparse.ArgumentParser()
    parser.add_argument("--observations", type=Path, default=OBSERVATIONS)
    parser.add_argument("--monthly", type=Decimal, default=PREVIEW_MONTHLY_BUDGET_DEFAULT_SGD)
    parser.add_argument("--solving-daily", type=Decimal, default=PREVIEW_SOLVING_DAILY_BUDGET_DEFAULT_SGD)
    parser.add_argument("--question-cap", type=Decimal, default=PREVIEW_QUESTION_BUDGET_CEILING_SGD)
    parser.add_argument("--per-user-day", type=int, default=PREVIEW_SOLVES_PER_DAY_DEFAULT)
    parser.add_argument("--users", type=int, default=300)
    parser.add_argument("--ocr-pages-per-user", type=int, default=4)
    args = parser.parse_args(argv)
    seen = observed(args.observations)
    result = plan(mean_cost=seen["mean_cost_sgd"], delivery_rate=seen["delivery_rate"], monthly=args.monthly,
                  solving_daily=args.solving_daily, question_cap=args.question_cap,
                  solves_per_user_day=args.per_user_day, users=args.users,
                  ocr_pages_per_user=args.ocr_pages_per_user)
    print(json.dumps({"observed_non_geometry": {k: str(v) if isinstance(v, Decimal) else v for k, v in seen.items()},
                      "plan": result}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
