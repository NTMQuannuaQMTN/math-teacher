"""Freeze the benchmark split: dev / validation / test (held-out), by whole question, stratified by topic.

Run (from services/api): uv run python scripts/make_splits.py   → benchmarks/splits/v1.json

- All parts of one question ("…/3a", "…/3b"; "…/IV.1", "…/IV.2") go to the same side, so no near-duplicate leaks.
- Within each topic, questions are ordered by a fixed hash; the first quarter (rounded up) is the held-out TEST set
  (identical to the held-out side used by scripts/multipath_experiment.py), the next fifth is VALIDATION, the rest DEV.
- The file is the source of truth afterwards: a re-run with new items appends them without moving existing ones.
  The test set is only for final comparisons (scripts/evaluate.py refuses it without --final-test).
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "benchmarks" / "authentic" / "exams-2023-2026.jsonl"
OUT = ROOT / "benchmarks" / "splits" / "v1.json"
TEST_PERCENT, VALIDATION_PERCENT = 25, 20


def question_key(item_id: str) -> str:
    exam, _, number = item_id.partition("/")
    part = re.fullmatch(r"([A-Z]+)\.\d+|(\d+)[a-z]", number)
    return f"{exam}/{part.group(1) or part.group(2)}" if part else item_id


def assign(items: list[dict[str, Any]]) -> dict[str, str]:
    topic_of: dict[str, str] = {}
    for item in items:
        topic_of.setdefault(question_key(item["id"]), item.get("topic") or "other")
    by_topic: dict[str, list[str]] = {}
    for key, topic in topic_of.items():
        by_topic.setdefault(topic, []).append(key)
    side: dict[str, str] = {}
    for keys in by_topic.values():
        keys.sort(key=lambda k: hashlib.sha256(k.encode()).hexdigest())
        test = -(-len(keys) * TEST_PERCENT // 100)
        validation = -(-len(keys) * VALIDATION_PERCENT // 100)
        for i, key in enumerate(keys):
            side[key] = "test" if i < test else "validation" if i < test + validation else "dev"
    return side


def main() -> None:
    items = [json.loads(line) for line in BENCH.read_text(encoding="utf-8").splitlines() if line.strip()]
    previous = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else None
    fresh = assign(items)
    questions: dict[str, str] = dict(previous["questions"]) if previous else {}
    for key, value in fresh.items():
        questions.setdefault(key, value)  # never move a question that already has a side
    split = {"version": "v1", "rule": f"question-level, stratified by topic, sha256 order; test {TEST_PERCENT}%, "
                                      f"validation {VALIDATION_PERCENT}%, dev rest",
             "questions": dict(sorted(questions.items())),
             "items": {item["id"]: questions[question_key(item["id"])] for item in items}}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(split, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    counts: dict[str, dict[str, int]] = {}
    for item in items:
        side = split["items"][item["id"]]
        row = counts.setdefault(side, {})
        row[item.get("topic") or "other"] = row.get(item.get("topic") or "other", 0) + 1
        if item.get("expected"):
            row["with_answer"] = row.get("with_answer", 0) + 1
    print(json.dumps(counts, ensure_ascii=False))
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
