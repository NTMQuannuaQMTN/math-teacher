"""The frozen evaluation fixtures (tests/fixtures/evaluation) are byte-identical to the historical inputs listed in
PROVENANCE.json, so the calibration and equality-notes tests check the real frozen data, not a re-creation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "evaluation"
PROVENANCE = json.loads((FIXTURES / "PROVENANCE.json").read_text(encoding="utf-8"))


def test_every_fixture_matches_its_recorded_hash_and_size() -> None:
    entries = PROVENANCE["fixtures"]
    assert len(entries) == 6
    for rel, entry in entries.items():
        data = (FIXTURES / rel).read_bytes()
        assert hashlib.sha256(data).hexdigest() == entry["sha256"], rel
        assert len(data) == entry["bytes"], rel


def test_no_unlisted_files_in_the_fixture_tree() -> None:
    present = {p.relative_to(FIXTURES).as_posix() for p in FIXTURES.rglob("*") if p.is_file()}
    assert present == set(PROVENANCE["fixtures"]) | {"PROVENANCE.json"}
