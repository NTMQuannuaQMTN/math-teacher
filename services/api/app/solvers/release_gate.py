"""Release gate: solving opens in the free preview only after a held-out evaluation of THIS solving code met the bar.

PREVIEW_SOLVING_ENABLED is the operator's switch; this gate is the evidence it needs. Under
DEPLOYMENT_PROFILE=free-preview the solving routes stay refused (403 `feature_disabled`, `details.gate`) and queued
solve jobs are not run unless `release_gate.json` (next to this file, shipped in the API image):

1. is a gate record written by `scripts/preview_gate.py --write-gate` from a held-out run;
2. names the solving code as it is now (`fingerprint()`: every source file that shapes a solution, its checks, its
   labels and its hints), the same PIPELINE_VERSION, the same solve settings and the same models;
3. carries metrics that meet its bar, recomputed here (`bar_failures`), not taken from a stored "passed" field;
4. carries a human review of the step correctness of the lessons the run showed (a teacher reads them; an automatic
   check cannot tell a valid argument from a plausible one).

Any change to the solving code, its settings or its models closes the gate until a new evaluation passes. That is
intended: the evidence is about one pipeline, not about later edits.

The bar (`Bar`) is a proposal for the owner to confirm before the first gated run. It is written into the record, so a
changed bar is visible in review. Other profiles never consult the gate.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, fields
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .schemas import PIPELINE_VERSION

if TYPE_CHECKING:
    from ..config import Settings
    from ..providers.catalog import ModelCatalog, Tier
    from ..providers.gateway import LLMGateway

APP = Path(__file__).resolve().parents[1]
GATE_FILE = Path(__file__).with_name("release_gate.json")
RECORD_VERSION = 1
# What shapes a student-facing solution: generation and its prompts, formalization and verification, the examiner and
# editor, acceptance and trust labels, curriculum policy, hint presentation, provider call handling, the solve job.
FINGERPRINT_PATHS = ("agents", "solvers", "verification", "tools", "curriculum", "tutoring/auxiliary.py",
                     "tutoring/hints.py", "providers/gateway.py", "providers/soclaas.py", "workers/solve_job.py")
# Settings that change what a solve does (config.Settings).
SOLVE_SETTINGS = ("question_budget_sgd", "solve_max_revisions", "solve_critic_enabled", "solve_editor_enabled",
                  "solve_escalate_thinking", "solve_time_budget_seconds", "solve_call_timeout_seconds",
                  "solve_geometry_thinking_first", "reasoning_mode", "hints_before_solution",
                  "min_hints_before_solution")
# Model tiers a non-geometry solve calls (geometry is not offered in the preview).
SOLVE_TIERS: tuple[Tier, ...] = ("fast", "reasoning")


@dataclass(frozen=True)
class Bar:
    """Proposed launch bar on the frozen held-out set (scripts/preview_gate.py defines every metric)."""

    min_items: int = 20  # problems in the run (non-geometry, unexposed test items: 24)
    max_provider_failure_rate: float = 0.10  # solves lost to the provider: above this the run says nothing
    max_wrong_verified: int = 0  # a wrong answer, or a lesson with a step error, labelled "Đã kiểm chứng"
    max_wrong_lessons: int = 1  # wrong answers shown at all (labelled best effort), over the whole run
    min_exact_answer_rate: float = 0.50  # right answers shown / problems with a machine-checkable answer
    min_step_correct_rate: float = 0.90  # shown lessons a teacher found correct from start to end
    max_p50_seconds: float = 300.0
    max_p90_seconds: float = 900.0
    max_mean_cost_sgd: float = 0.15  # the budget plan (scripts/solve_cost_model.py) assumes this

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> Bar:
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})


def bar_failures(bar: Bar, metrics: dict[str, Any]) -> list[str]:
    """Every way `metrics` (scripts/preview_gate.metrics) misses `bar`; empty means the bar is met."""
    def num(key: str) -> float | None:
        value = metrics.get(key)
        return None if value is None else float(value)

    checks: list[tuple[str, float | None, str, float]] = [
        ("items", num("items"), ">=", bar.min_items),
        ("provider_failure_rate", num("provider_failure_rate"), "<=", bar.max_provider_failure_rate),
        ("wrong_verified", num("wrong_verified"), "<=", bar.max_wrong_verified),
        ("wrong_lessons", num("wrong_lessons"), "<=", bar.max_wrong_lessons),
        ("exact_answer_rate", num("exact_answer_rate"), ">=", bar.min_exact_answer_rate),
        ("step_correct_rate", num("step_correct_rate"), ">=", bar.min_step_correct_rate),
        ("p50_seconds", num("p50_seconds"), "<=", bar.max_p50_seconds),
        ("p90_seconds", num("p90_seconds"), "<=", bar.max_p90_seconds),
        ("mean_cost_sgd", num("mean_cost_sgd"), "<=", bar.max_mean_cost_sgd),
    ]
    failures = []
    for name, value, op, limit in checks:
        if value is None:
            failures.append(f"{name}: not measured")
        elif (op == ">=" and value < limit) or (op == "<=" and value > limit):
            failures.append(f"{name}: {value:g} (bar {op} {limit:g})")
    return failures


def _files(root: Path = APP) -> list[Path]:
    found: list[Path] = []
    for rel in FINGERPRINT_PATHS:
        path = root / rel
        if path.is_file():
            found.append(path)
        elif path.is_dir():
            found.extend(p for p in path.rglob("*") if p.is_file() and p.suffix in (".py", ".json")
                         and "__pycache__" not in p.parts and p.name != GATE_FILE.name)
    return sorted(found)


@cache
def fingerprint(root: Path = APP) -> str:
    """SHA-256 over the relative path and bytes of every solving source file (release_gate.json excluded)."""
    digest = hashlib.sha256()
    for path in _files(root):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def solve_settings(settings: Settings) -> dict[str, str]:
    return {name: str(getattr(settings, name)) for name in SOLVE_SETTINGS}


def solve_models(catalog: ModelCatalog) -> dict[str, str]:
    return {tier: catalog.for_tier(tier).id for tier in SOLVE_TIERS}


def read_record(path: Path = GATE_FILE) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def problems(settings: Settings, catalog: ModelCatalog | None, record: dict[str, Any] | None = None,
             root: Path = APP) -> list[str]:
    """Why the gate is closed for this deployment (empty: the evaluation covers exactly what would run)."""
    if record is None:
        record = read_record()
    if record is None:
        return ["no release gate record (services/api/app/solvers/release_gate.json)"]
    if record.get("version") != RECORD_VERSION:
        return [f"release gate record version {record.get('version')!r} is not {RECORD_VERSION}"]
    found: list[str] = []
    evaluation = record.get("eval") or {}
    if not evaluation.get("run"):
        found.append("no held-out evaluation run recorded")
    if record.get("fingerprint") != fingerprint(root):
        found.append("the solving code changed since the evaluation (fingerprint differs)")
    if record.get("pipeline_version") != PIPELINE_VERSION:
        found.append(f"pipeline version {record.get('pipeline_version')!r} evaluated, {PIPELINE_VERSION!r} runs")
    for name, value in solve_settings(settings).items():
        if (record.get("settings") or {}).get(name) != value:
            found.append(f"setting {name.upper()} differs from the evaluated value")
    if catalog is None:
        found.append("no model catalogue: the evaluated models cannot be confirmed")
    else:
        for tier, model in solve_models(catalog).items():
            if (record.get("models") or {}).get(tier) != model:
                found.append(f"model for tier '{tier}' differs from the evaluated one")
    review = record.get("human_review") or {}
    if not (review.get("reviewer") and review.get("reviewed_on") and isinstance(review.get("lessons"), int)):
        found.append("no human review of the shown lessons' steps")
    bar = Bar.from_record(record.get("bar") or {})
    if bar != Bar():
        found.append("the record's bar differs from the code's bar (app/solvers/release_gate.Bar)")
    found.extend("bar not met: " + f for f in bar_failures(bar, evaluation.get("metrics") or {}))
    return found


def solving_closed(settings: Settings, gateway: LLMGateway | None) -> list[str]:
    """Why solving is refused here (empty: open). Other profiles never consult the gate."""
    if not settings.solving_available:
        return ["PREVIEW_SOLVING_ENABLED is not true"]
    if settings.deployment_profile != "free-preview":
        return []
    return problems(settings, gateway.catalog if gateway is not None else None)


def closed_record(note: str) -> dict[str, Any]:
    """The record committed while no evaluation has passed (keeps the bar visible next to the code)."""
    return {"version": RECORD_VERSION, "passed": False, "note": note, "fingerprint": None,
            "pipeline_version": None, "settings": {}, "models": {}, "eval": {}, "human_review": None,
            "bar": asdict(Bar())}
