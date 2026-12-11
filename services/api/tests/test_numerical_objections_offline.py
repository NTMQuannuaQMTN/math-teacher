from __future__ import annotations

import copy
import hashlib
import json
import socket
from pathlib import Path

import pytest

from app.tools import sandbox
from scripts.numerical_objections_offline import certificate_matches, evaluate, offline_network, validate_bounded

FIXTURE = Path(__file__).parent / "fixtures/offline_proof_first/numerical_objections_saved.json"
SAVED = json.loads(FIXTURE.read_text())["cases"]


def case() -> dict:
    return {"id": "authored-exact-control", "variables": ["x"], "domains": {"x": "real"},
            "assignment": {"x": "2"}, "conditions": ["x>0"], "lhs": "x", "rhs": "3", "claimed_relation": "neq"}


@pytest.mark.parametrize("saved", SAVED, ids=lambda saved: saved["spec"]["id"])
async def test_saved_numeric_components_match_independent_math_expectations(saved: dict) -> None:
    for reference in saved["source_issues"]:
        digest = hashlib.sha256(json.dumps(reference["issue"], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        assert digest == reference["issue_sha256"]
    certificate = await validate_bounded(saved["spec"])
    assert certificate["status"] == saved["expected_status"], certificate
    assert all(item["holds"] for item in certificate["checks"])
    if saved["spec"]["variables"]:
        assert certificate["checks"]
    assert await certificate_matches(saved["spec"], certificate)


def test_hanoi_probability_reference_is_independently_exhaustive() -> None:
    favourable = {k * k + (k + 1) ** 2 for k in range(125) if k * k + (k + 1) ** 2 < 125}
    assert favourable == {1, 5, 13, 25, 41, 61, 85, 113}
    assert len(range(125)) == 125 and len(favourable) == 8


@pytest.mark.parametrize("mutation", ["missing_assignment", "extra_assignment", "missing_domain", "unknown_hypothesis",
                                      "approximate_value", "symbolic_value", "nonfinite_value", "complex_value",
                                      "constant_complex_intermediate", "code", "unreadable_condition",
                                      "unsupported_function"])
def test_uncertain_or_incomplete_inputs_never_certify_an_objection(mutation: str) -> None:
    data = case()
    if mutation == "missing_assignment":
        data["assignment"] = {}
    elif mutation == "extra_assignment":
        data["assignment"]["y"] = "1"
    elif mutation == "missing_domain":
        data["domains"] = {}
    elif mutation == "unknown_hypothesis":
        data["conditions"] = ["y>0"]
    elif mutation == "approximate_value":
        data["assignment"]["x"] = "1.41421356"
    elif mutation == "symbolic_value":
        data["assignment"]["x"] = "y"
    elif mutation == "nonfinite_value":
        data["assignment"]["x"] = "1/0"
    elif mutation == "complex_value":
        data["assignment"]["x"] = "sqrt(-1)"
    elif mutation == "constant_complex_intermediate":
        data["lhs"] = "sqrt(-1)^2"
    elif mutation == "code":
        data["lhs"] = "__import__('os').system('false')"
    elif mutation == "unreadable_condition":
        data["conditions"] = ["x is nice"]
    else:
        data["lhs"] = "sin(x)"
    assert evaluate(data)["status"] == "unknown"


@pytest.mark.parametrize("lhs, assignment, domain, conditions", [
    ("x/x", "0", "real", []),
    ("(x-2)/(x-2)", "2", "real", []),
    ("sqrt(x)^2", "-1", "real", []),
    ("x^(-1)", "0", "real", []),
    ("x^0", "0", "real", []),
    ("x", "1/2", "integer", []),
    ("x", "0", "positive_integer", []),
    ("x", "-1", "natural", []),
    ("x", "2", "real", ["x<0"]),
    ("x", "2", "real", ["x/x==1", "x>3"]),
])
def test_every_written_domain_restriction_survives_simplification(
    lhs: str, assignment: str, domain: str, conditions: list[str],
) -> None:
    data = {**case(), "lhs": lhs, "assignment": {"x": assignment}, "domains": {"x": domain}, "conditions": conditions}
    assert evaluate(data)["status"] == "invalid_witness"


@pytest.mark.parametrize("tamper", ["drop_checks", "flip_status", "change_value", "remove_hypothesis", "change_domain"])
async def test_incomplete_or_rebound_certificates_are_rejected(tamper: str) -> None:
    data = case()
    certificate = await validate_bounded(data)
    assert certificate["status"] == "claim_holds"
    if tamper == "drop_checks":
        certificate["checks"] = []
    elif tamper == "flip_status":
        certificate["status"] = "claim_refuted"
    elif tamper == "change_value":
        certificate["lhs_exact"] = "3"
    elif tamper == "remove_hypothesis":
        data["conditions"] = []
    else:
        data["domains"]["x"] = "integer"
    assert not await certificate_matches(data, certificate)


async def test_hard_deadline_is_unknown_and_child_is_cleaned_up() -> None:
    before = set(sandbox._running)
    result = await validate_bounded(case(), deadline_seconds=0.00001)
    assert result["status"] == "unknown" and result["reason"] == "timeout"
    assert set(sandbox._running) == before


def test_numeric_component_validation_cannot_mutate_or_clear_the_original_issue() -> None:
    saved = copy.deepcopy(SAVED[0])
    original = copy.deepcopy(saved)
    assert evaluate(saved["spec"])["status"] == "claim_refuted"
    assert saved == original
    assert all(ref["issue"]["severity"] == "error" for ref in saved["source_issues"])


@pytest.mark.parametrize("family", [socket.AF_UNIX, socket.AF_INET, socket.AF_INET6])
@pytest.mark.parametrize("method", ["connect", "connect_ex"])
def test_offline_guard_allows_process_control_and_blocks_all_ip_connections(
    monkeypatch: pytest.MonkeyPatch, family: int, method: str,
) -> None:
    reached = []

    def fake(sock, address):
        reached.append(address)
        return 0

    monkeypatch.setattr(socket.socket, method, fake)
    with socket.socket(family, socket.SOCK_STREAM) as sock, offline_network():
        if family == socket.AF_UNIX:
            assert getattr(sock, method)("dummy-process-control") == 0 and reached
        else:
            with pytest.raises(RuntimeError, match="Network disabled"):
                getattr(sock, method)(("127.0.0.1", 9))
            assert not reached


def test_offline_guard_refuses_dns() -> None:
    with offline_network(), pytest.raises(RuntimeError, match="Network disabled"):
        socket.getaddrinfo("example.invalid", 443)


def test_false_numeric_premise_does_not_clear_saved_blocking_findings() -> None:
    from app.agents.critic import Critique
    from app.agents.orchestrator import Attempt
    from app.diagnostics.evidence import digest
    from app.solvers.schemas import ModelSolution
    from scripts.proof_first_candidate import ProofFirstSolution, as_production, proof_first_json

    saved = json.loads(FIXTURE.read_text())["policy_regression"]
    original = ModelSolution.model_validate(saved["solution"])
    critique = Critique.model_validate(saved["critique"])
    assert digest(original) == saved["reviewed_solution_digest"]
    before = Attempt(original, [], [], "UNVERIFIED", None, critique, [],
                     reviewed_digest=digest(original)).acceptance()
    assert evaluate(SAVED[0]["spec"])["status"] == "claim_refuted"
    converted = as_production(ProofFirstSolution.model_validate(proof_first_json(original)))
    after = Attempt(converted, [], [], "UNVERIFIED", None, critique, [],
                    reviewed_digest=digest(converted)).acceptance()
    assert before.record() == after.record()
    assert after.reason == "blocking_findings" and after.withheld
    assert critique.model_dump() == saved["critique"]
