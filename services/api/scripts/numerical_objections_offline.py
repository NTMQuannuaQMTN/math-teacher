"""Offline arithmetic audits of MANUALLY specified components of examiner objections.

Never parses free-text objections or infers missing hypotheses. Never changes a Critique, lesson,
acceptance decision or examiner input. A witness check does not grade an entire proof.
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import socket
from contextlib import ExitStack, contextmanager
from typing import Any, Literal
from unittest.mock import patch

import sympy as sp
from pydantic import BaseModel, ConfigDict, Field

from app.tools import sandbox
from app.tools.expr import ExpressionError, parse


class NumericalCase(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    id: str = Field(min_length=1, max_length=100)
    variables: list[str] = Field(max_length=8)
    domains: dict[str, Literal["real", "integer", "positive_integer", "natural"]]
    assignment: dict[str, str]
    conditions: list[str] = Field(max_length=16)
    lhs: str = Field(min_length=1, max_length=300)
    rhs: str = Field(min_length=1, max_length=300)
    claimed_relation: Literal["eq", "neq"]


def case_digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _read(text: str, names: set[str], guards: list[tuple[str, Any]]) -> Any:
    # Deliberately smaller than the production parser: exact rational arithmetic and square roots only.
    if not isinstance(text, str) or len(text) > 300:
        raise ExpressionError("unsupported expression length")
    source = re.sub(r"(?<![<>=!])=(?!=)", "==", text.replace("^", "**"))
    tree = ast.parse(source, mode="eval")
    local_guards: list[tuple[str, Any]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and (isinstance(node.value, float) or isinstance(node.value, bool)):
            raise ExpressionError("approximate or Boolean literals are not exact numeric evidence")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in {"sqrt", "Abs"}:
                raise ExpressionError("unsupported function")
            if node.func.id == "sqrt" and len(node.args) == 1:
                local_guards.append(("nonnegative", parse(ast.unparse(node.args[0]), names, guards)))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            local_guards.append(("nonzero", parse(ast.unparse(node.right), names, guards)))
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
            power = node.right
            if isinstance(power, ast.UnaryOp) and isinstance(power.op, ast.USub):
                power = power.operand
            if not isinstance(power, ast.Constant) or type(power.value) is not int or abs(power.value) > 12:
                raise ExpressionError("unsupported exponent")
            if isinstance(node.right, ast.UnaryOp) or power.value == 0:
                local_guards.append(("nonzero", parse(ast.unparse(node.left), names, guards)))
        if isinstance(node, ast.Name) and node.id in {"pi", "E", "oo", "true", "false"}:
            raise ExpressionError("unsupported constant")
    for kind, expression in local_guards:
        if not expression.free_symbols:
            valid = _number(expression) and (expression.is_zero is False if kind == "nonzero"
                                             else expression.is_nonnegative is True)
            if not valid:
                raise ExpressionError("constant expression has an invalid real domain")
    guards.extend(local_guards)
    return parse(text, names, guards)


def _number(value: Any) -> bool:
    return (isinstance(value, sp.Expr) and not value.free_symbols and value.is_real is True
            and value.is_finite is True and value.is_algebraic is True)


def evaluate(payload: dict[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {"case_sha256": case_digest(payload), "status": "unknown",
                              "scope": "specified arithmetic claim only; no proof or acceptance decision"}
    try:
        case = NumericalCase.model_validate(payload)
        names = set(case.variables)
        if len(names) != len(case.variables) or set(case.assignment) != names or set(case.domains) != names:
            raise ValueError("Every variable needs exactly one assignment and an explicit domain")
        if any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,15}", name) for name in names):
            raise ValueError("invalid variable name")
        assignment = {}
        for name, text in case.assignment.items():
            number = _read(text, set(), [])
            if not _number(number):
                raise ValueError("non-real, non-finite or symbolic assignment")
            assignment[sp.Symbol(name)] = number
        checks = []
        for name in case.variables:
            value, domain = assignment[sp.Symbol(name)], case.domains[name]
            valid = (domain == "real" or (value.is_integer is True and (
                domain == "integer" or (domain == "natural" and value.is_nonnegative is True)
                or (domain == "positive_integer" and value.is_positive is True))))
            checks.append({"kind": "domain", "variable": name, "domain": domain, "holds": bool(valid)})
        guards: list[tuple[str, Any]] = []
        lhs = _read(case.lhs, names, guards)
        rhs = _read(case.rhs, names, guards)
        conditions = [(text, _read(text, names, guards)) for text in case.conditions]
        for kind, expression in guards:
            value = expression.subs(assignment, simultaneous=True)
            if not _number(value) or kind not in {"nonzero", "nonnegative"}:
                raise ValueError("unsupported or unresolved expression domain")
            holds = value.is_zero is False if kind == "nonzero" else value.is_nonnegative is True
            checks.append({"kind": kind, "expression": str(expression), "holds": holds})
        for text, condition in conditions:
            if not isinstance(condition, (sp.logic.boolalg.Boolean, bool)):
                raise ValueError("hypothesis is not a readable Boolean relation")
            value = (sp.true if condition else sp.false) if isinstance(condition, bool) else condition.subs(
                assignment, simultaneous=True)
            value = sp.simplify(value)
            if value not in (sp.true, sp.false):
                raise ValueError("unresolved hypothesis")
            checks.append({"kind": "hypothesis", "expression": text, "holds": value is sp.true})
        result["checks"] = checks
        if not all(check["holds"] for check in checks):
            return {**result, "status": "invalid_witness", "reason": "A stated domain or restriction fails"}
        left, right = lhs.subs(assignment, simultaneous=True), rhs.subs(assignment, simultaneous=True)
        if not _number(left) or not _number(right):
            raise ValueError("comparison is not finite exact real arithmetic")
        difference = sp.simplify(sp.radsimp(left - right))
        zero = difference.is_zero
        if zero is None:
            raise ValueError("exact comparison unresolved")
        holds = zero if case.claimed_relation == "eq" else not zero
        return {**result, "status": "claim_holds" if holds else "claim_refuted", "lhs_exact": str(left),
                "rhs_exact": str(right), "difference_exact": str(difference), "relation": case.claimed_relation,
                "assignment": {name: str(assignment[sp.Symbol(name)]) for name in case.variables}}
    except (ValueError, TypeError, AttributeError, SyntaxError, OverflowError) as exc:
        return {**result, "status": "unknown", "reason": str(exc)[:240]}


@contextmanager
def offline_network():
    """Allow only local Unix process-control sockets; refuse IP connections and DNS."""
    def no_dns(*_args, **_kwargs):
        raise RuntimeError("Network disabled in offline diagnostics")

    with ExitStack() as stack:
        for name in ("connect", "connect_ex"):
            original = getattr(socket.socket, name)

            def guarded(sock, address, _original=original):
                if sock.family != socket.AF_UNIX:
                    raise RuntimeError("Network disabled in offline diagnostics")
                return _original(sock, address)

            stack.enter_context(patch.object(socket.socket, name, guarded))
        stack.enter_context(patch.object(socket, "getaddrinfo", no_dns))
        yield


def stream_validation(payload: dict[str, Any]):
    with offline_network():
        yield evaluate(payload)


async def validate_bounded(payload: dict[str, Any], deadline_seconds: float = 3) -> dict[str, Any]:
    # Reuse the production kill-and-join machinery with a FIXED offline-only child target.
    outcome = await sandbox._await_worker(
        sandbox._stream_blocking, "scripts.numerical_objections_offline:stream_validation", payload, deadline_seconds)
    if outcome.status != "complete" or len(outcome.items) != 1:
        return {"case_sha256": case_digest(payload), "status": "unknown", "reason": outcome.status}
    return outcome.items[0]


async def certificate_matches(payload: dict[str, Any], certificate: dict[str, Any]) -> bool:
    if certificate.get("status") not in {"claim_holds", "claim_refuted"}:
        return False
    return certificate == await validate_bounded(payload)
