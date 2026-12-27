"""Re-grade pack for the clarity fix after the teacher's gate-1 grades (2026-12-27). No model calls.

  uv run python scripts/clarity_regrade.py      # benchmarks/results/eval-gate-1.regrade.md + .regrade.csv

For each lesson the teacher marked unclear, it prints the problem, the reference, the teacher's note, the lesson as
gate-1 showed it (pipeline solve-2026.11.5) and the offline repair (tests/fixtures/clarity_2026_12_27/lessons.json).
The repairs were written by hand without a model call: they show the target presentation the new prompt rules ask
for. They are NOT pipeline outputs and do not count towards any gate metric; only a new approved run can.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/clarity_2026_12_27/lessons.json"
RESULTS = ROOT / "benchmarks/results"
FIELDS = ["lesson", "id", "steps_before", "steps_after", "chars_before", "chars_after", "grade", "note"]


def step_count(parts: list[dict[str, Any]]) -> int:
    return sum(len(p["steps"]) for p in parts)


def char_count(parts: list[dict[str, Any]]) -> int:
    return sum(len(s) for p in parts for s in p["steps"])


def _lesson(parts: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for part in parts:
        out.append(f"*Ý {part.get('label') or '—'}*")
        out += [f"{n}. {step}" for n, step in enumerate(part["steps"], 1)]
        out += ["", f"Kết luận: {part['final_answer_latex']}", ""]
    return out


def render(data: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    lessons = data["lessons"]
    md = ["# Gate-1 clarity fix: lessons to re-grade", "",
          f"{len(lessons)} lessons the teacher marked unclear in gate-1. For each one: the lesson as shown "
          f"(BEFORE, {data['source']}) and an offline repair (AFTER).", "",
          "**The AFTER lessons were written by hand, without a model call.** They show the presentation that the new "
          "prompt rules (solve-2026.12.1) ask for. They are not pipeline outputs and do not count towards the release "
          "gate. Grade AFTER `dung` / `sai` in the CSV; the note says what is still unclear.", ""]
    sheet = []
    for lesson in lessons:
        before, after = lesson["before"]["parts"], lesson["after"]["solution"]["parts"]
        md += [f"## {lesson['lesson']}. {lesson['id']} ({lesson['topic']})", "",
               "**Đề.** " + lesson["problem"], "", "**Đáp án tham khảo.** " + lesson["reference"], "",
               "**Nhận xét của giáo viên (gate-1).** " + lesson["teacher_note"], ""]
        if lesson.get("adjudication"):
            md += ["**Correctness adjudication.** " + lesson["adjudication"], ""]
        md += [f"### BEFORE: gate-1 lesson ({step_count(before)} steps, {char_count(before)} characters)", ""]
        md += _lesson(before)
        md += [f"### AFTER: offline repair ({step_count(after)} steps, {char_count(after)} characters)", ""]
        md += _lesson(after)
        sheet.append({"lesson": str(lesson["lesson"]), "id": lesson["id"], "steps_before": str(step_count(before)),
                      "steps_after": str(step_count(after)), "chars_before": str(char_count(before)),
                      "chars_after": str(char_count(after)), "grade": "", "note": ""})
    return "\n".join(md) + "\n", sheet


def main(argv: list[str] | None = None) -> int:
    del argv
    md, sheet = render(json.loads(FIXTURE.read_text(encoding="utf-8")))
    (RESULTS / "eval-gate-1.regrade.md").write_text(md, encoding="utf-8")
    with (RESULTS / "eval-gate-1.regrade.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(sheet)
    print(f"{len(sheet)} lessons to re-grade: eval-gate-1.regrade.md / eval-gate-1.regrade.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
