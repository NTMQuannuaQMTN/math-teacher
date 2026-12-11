"""Replay saved replies and audit specified numerical objections. NEVER generates or judges with a model.

Run from services/api: python -m scripts.proof_first_offline --saved-root PATH --output PATH
"""
from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
from collections import Counter
from pathlib import Path

from pydantic import ValidationError

from app.agents.critic import critic_user
from app.api.v1.serialize import solution_out
from app.diagnostics.evidence import digest
from app.models import Solution
from app.providers.gateway import extract_json
from app.solvers.schemas import ModelSolution
from scripts.numerical_objections_offline import certificate_matches, offline_network, validate_bounded
from scripts.proof_first_candidate import INSTRUCTION, PART_ORDER, ProofFirstSolution, as_production, proof_first_json

API = Path(__file__).resolve().parents[1]
FIXTURE = API / "tests/fixtures/offline_proof_first/numerical_objections_saved.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def production_hashes() -> dict[str, str]:
    files = [*sorted((API / "app").rglob("*.py")), API / "config/models.json"]
    return {str(path.relative_to(API)): sha(path) for path in files}


def replay(saved_root: Path) -> dict:
    rows, finals = [], []
    paths = [*sorted((saved_root / "private").glob("*.jsonl")),
             *sorted((saved_root / "postfix-hanoi/private").glob("*.jsonl"))]
    if len(paths) != 7:
        raise ValueError("Expected the six frozen runs and the separate Hanoi follow-up; refusing partial selection")
    for path in paths:
        records = [json.loads(line) for line in path.read_text().splitlines()]
        starts = {row["id"]: row for row in records if row.get("event") == "start"}
        for row in records:
            if row.get("event") != "end" or row.get("kind") != "format_round":
                continue
            parent = starts.get(starts.get(row["id"], {}).get("parent_id"), {})
            if parent.get("schema") != "solution":
                continue
            record = {"source": str(path), "source_sha256": sha(path), "event_id": row["id"],
                      "original_outcome": row.get("outcome"), "source_phase": path.parent.parent.name}
            text = row.get("returned_content", {}).get("text", "")
            try:
                original = ModelSolution.model_validate(extract_json(text))
            except (ValueError, ValidationError) as exc:
                try:
                    ProofFirstSolution.model_validate(extract_json(text))
                except (ValueError, ValidationError):
                    record.update(status="not_replayable", error=type(exc).__name__, candidate_also_rejected=True)
                else:
                    raise AssertionError("Candidate recovered an invalid reply unexpectedly; inspect before continuing")
            else:
                data = proof_first_json(original)
                candidate = as_production(ProofFirstSolution.model_validate(data))
                assert candidate.model_dump_json() == original.model_dump_json()
                assert digest(candidate) == digest(original)
                assert critic_user("same question", candidate) == critic_user("same question", original)
                assert all(tuple(part) == PART_ORDER for part in data["parts"])
                record.update(status="identical_mathematics", digest_unchanged=True, examiner_input_unchanged=True,
                              generation_improvement_measured=False)
            rows.append(record)
        stored_path = path.with_name(path.stem + "-result.json")
        raw = json.loads(stored_path.read_text())["solution"]
        changed = copy.deepcopy(raw)
        result = changed["result"]
        for value in [result, result.get("withheld_attempt") or {}]:
            if value.get("solution"):
                value["solution"] = as_production(ProofFirstSolution.model_validate(
                    proof_first_json(ModelSolution.model_validate(value["solution"])))).model_dump(mode="json")
        before = solution_out(Solution(**raw), 1, revealed=True, hints_revealed=10).model_dump(mode="json")
        after = solution_out(Solution(**changed), 1, revealed=True, hints_revealed=10).model_dump(mode="json")
        assert before == after
        finals.append({"source": str(stored_path), "source_sha256": sha(stored_path),
                       "acceptance": before["acceptance"], "student_response_unchanged": True})
    return {"attempts": rows, "counts": dict(Counter(row["status"] for row in rows)), "stored_final_rows": finals}


def validate_sources(saved_root: Path, cases: list[dict]) -> None:
    root = saved_root.resolve()
    cached = {}
    for case in cases:
        for ref in case["source_issues"]:
            source = (root / ref["source_relative"]).resolve()
            if not source.is_relative_to(root):
                raise ValueError("Issue provenance must remain inside the supplied saved evidence")
            if source not in cached:
                cached[source] = (sha(source), [json.loads(line) for line in source.read_text().splitlines()])
            source_hash, records = cached[source]
            if source_hash != ref["source_sha256"]:
                raise ValueError("Saved evidence hash changed")
            event = next(row for row in records if row.get("id") == ref["event_id"] and row.get("event") == "end")
            issue = event["findings"]["issues"][ref["issue_index"]]
            issue_hash = hashlib.sha256(json.dumps(issue, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if issue != ref["issue"] or issue_hash != ref["issue_sha256"]:
                raise ValueError("Numerical case is not linked to the exact saved examiner issue")


async def run(saved_root: Path, output: Path) -> dict:
    await asyncio.to_thread(output.mkdir, parents=True, exist_ok=True)
    before = production_hashes()
    replayed = replay(saved_root)
    saved = json.loads(FIXTURE.read_text())
    await asyncio.to_thread(validate_sources, saved_root, saved["cases"])
    numeric = []
    for case in saved["cases"]:
        certificate = await validate_bounded(case["spec"])
        valid = await certificate_matches(case["spec"], certificate)
        if certificate["status"] != case["expected_status"] or not valid:
            raise ValueError((case["spec"]["id"], certificate))
        numeric.append({"id": case["spec"]["id"], "source_issue_count": len(case["source_issues"]),
                        "scope": case["scope"], "certificate": certificate, "certificate_revalidated": valid,
                        "examiner_issue_removed_or_downgraded": False})
    after = production_hashes()
    if before != after:
        raise RuntimeError("Production files changed during the offline experiment")
    manifest = {"schema": ProofFirstSolution.model_json_schema(), "system_suffix": INSTRUCTION,
                "status": "offline candidate, disconnected from production", "no_model_calls": True}
    target = output / "candidate-schema-and-instruction.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    report = {"scope": "Offline compatibility replay and manually transcribed arithmetic components only.",
              "proof_first": replayed, "numerical_objections": numeric,
              "numerical_coverage": {"cases": len(numeric), "saved_issue_components": sum(
                  row["source_issue_count"] for row in numeric), "all_71_examiner_issues_validated": False},
              "production_files_unchanged": before == after, "production_hashes": before,
              "paid_calls": 0, "generation_accuracy_or_latency_measured": False,
              "decision": "Keep disconnected. Saved-output reordering is not evidence of better generated proofs.",
              "limitations": ["Translations and domain assumptions are explicitly authored, not inferred from prose.",
                              "Exact point checks do not grade complete proofs or objections.",
                              "A false numeric premise does not clear findings or acceptance requirements."]}
    (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    with offline_network():
        report = asyncio.run(run(args.saved_root.resolve(), args.output.resolve()))
    print(json.dumps({"replay": report["proof_first"]["counts"], "numerical": report["numerical_coverage"],
                      "paid_calls": 0, "production_files_unchanged": True}))


if __name__ == "__main__":
    main()
