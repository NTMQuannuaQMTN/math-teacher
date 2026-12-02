"""Exact, bounded checks of finite modular claims (no model, no code execution).

Two claim shapes, each over an explicit finite domain of integers:
- congruence:  for every x in D, lhs(x) ≡ rhs(x) (mod m)
- permutation: x ↦ f(x) (mod m) maps the residue set D one-to-one onto itself

Expressions come from `app.tools.expr.parse` (whitelisted AST → SymPy), parsed with SymPy evaluation OFF so nothing is
simplified away (e.g. (x-1)/(x*(x-1)) keeps its pole at x ≡ 1). They are then evaluated by `residue` below, which
knows only integers, the one variable, +, ·, integer powers and division by an invertible residue. A negative power
or a division by a residue that is not invertible modulo m makes the expression UNDEFINED at that point (never
silently replaced). Anything else (other symbols, functions, non-integer exponents) is unsupported.

Every result is exhaustive over the stated domain or inconclusive; nothing is sampled. Limits are explicit and the
same for congruences and permutations: MAX_MODULUS, MAX_DOMAIN (points per claim), MAX_CLAIM_WORK (points × size of
the parsed expressions, an estimate of the evaluation cost known BEFORE any point is evaluated) and the parser's own
size and exponent limits. A claim over a limit raises Unsupported (WorkLimit); it is never partly checked.
Timings (2026-11-30, the isolated dev machine): ≈2.7 million expression-node evaluations per second, so a
39-term polynomial (≈400 nodes on both sides) over 10 000 points costs 4·10⁶ work units and took 1.5 s; the captured
lessons' claims cost at most ≈6 000 units each.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import sympy as sp

from .expr import ExpressionError, parse

MAX_MODULUS = 10**6
MAX_DOMAIN = 100_000
MAX_CLAIM_WORK = 1_000_000  # ≈0.4 s per claim on the dev machine


class Unsupported(ValueError):
    """The claim cannot be represented faithfully by this checker."""


class WorkLimit(Unsupported):
    """The claim's estimated evaluation cost is over the allowed work (per claim or what is left for the solution)."""


class Undefined(ArithmeticError):
    """The expression has no value modulo m at this point (division by a non-invertible residue)."""


@dataclass(frozen=True)
class Domain:
    """A finite set of integers, described as written ("{2, 3, …, 106}", "x ≢ 0 (mod 107)", "ℤ*_107")."""

    values: tuple[int, ...]
    description: str

    def __post_init__(self) -> None:
        if not self.values:
            raise Unsupported("empty domain")
        if len(self.values) > MAX_DOMAIN:
            raise Unsupported(f"domain too large ({len(self.values)} > {MAX_DOMAIN})")
        if any(not isinstance(v, int) or isinstance(v, bool) for v in self.values):
            raise Unsupported("domain values must be integers")

    @classmethod
    def interval(cls, low: int, high: int, step: int = 1, description: str | None = None) -> Domain:
        if step <= 0 or high < low:
            raise Unsupported("empty or descending range")
        size = (high - low) // step + 1
        if size > MAX_DOMAIN:
            raise Unsupported(f"domain too large ({size} > {MAX_DOMAIN})")
        return cls(tuple(range(low, high + 1, step)), description or f"{{{low}, …, {high}}}")

    @classmethod
    def residues(cls, modulus: int, *, exclude: Iterable[int] = (), units: bool = False,
                 description: str | None = None) -> Domain:
        _check_modulus(modulus)
        if modulus > MAX_DOMAIN:  # checked before enumerating the residues
            raise Unsupported(f"domain too large ({modulus} > {MAX_DOMAIN})")
        excluded = {e % modulus for e in exclude}
        values = tuple(r for r in range(modulus) if r not in excluded and (not units or math.gcd(r, modulus) == 1))
        return cls(values, description or f"residues mod {modulus}")


@dataclass
class Result:
    outcome: str  # "confirmed" | "refuted" | "inconclusive"
    detail: str
    checked: int = 0  # domain points where the claim could be evaluated
    undefined: int = 0  # domain points where a side is undefined modulo m
    failures: int = 0
    witness: dict[str, Any] = field(default_factory=dict)
    work: int = 0  # the estimated cost charged for this check (points × expression nodes)

    @property
    def strength(self) -> str:
        return "exhaustive" if self.outcome in ("confirmed", "refuted") else "none"


def _check_modulus(modulus: int) -> None:
    if not isinstance(modulus, int) or isinstance(modulus, bool) or not 2 <= modulus <= MAX_MODULUS:
        raise Unsupported(f"modulus must be an integer in [2, {MAX_MODULUS}]")


def _nodes(*exprs: Any) -> int:
    return sum(sum(1 for _ in sp.preorder_traversal(e)) for e in exprs)


def _charge(points: int, exprs: tuple[Any, ...], max_work: int | None) -> int:
    """The work this check will cost, refused before any evaluation when it is over the limit."""
    work = points * _nodes(*exprs)
    limit = MAX_CLAIM_WORK if max_work is None else min(max_work, MAX_CLAIM_WORK)
    if work > limit:
        raise WorkLimit(f"estimated work {work} exceeds the limit {limit}")
    return work


def parse_expression(text: str, variable: str | None) -> Any:
    """Whitelisted parse with SymPy evaluation off (no simplification, so poles are kept)."""
    allowed = {variable} if variable else set()
    try:
        with sp.evaluate(False):
            expr = parse(text, allowed)
    except ExpressionError as exc:
        raise Unsupported(str(exc)) from exc
    # (A bare Symbol is also a SymPy Boolean: only relations and logical values are refused.)
    if isinstance(expr, sp.core.relational.Relational | sp.logic.boolalg.BooleanFunction
                  | sp.logic.boolalg.BooleanAtom):
        raise Unsupported("expected an expression, not a relation")
    return expr


def residue(expr: Any, variable: sp.Symbol | None, value: int, modulus: int) -> int:
    """The value of `expr` at variable = value, as a residue modulo `modulus` (exact). Raises Undefined/Unsupported."""
    if expr.is_Integer:
        return int(expr) % modulus
    if expr.is_Rational:
        return (int(expr.p) * _inverse(int(expr.q), modulus)) % modulus
    if expr.is_Symbol:
        if variable is None or expr != variable:
            raise Unsupported(f"unknown symbol {expr}")
        return value % modulus
    if expr.is_Add:
        return sum(residue(a, variable, value, modulus) for a in expr.args) % modulus
    if expr.is_Mul:
        product = 1
        for a in expr.args:
            product = (product * residue(a, variable, value, modulus)) % modulus
        return product
    if expr.is_Pow:
        base, exponent = expr.args
        if not exponent.is_Integer:
            if exponent.is_Mul or exponent.is_Add:  # e.g. -1 written unevaluated as Mul(-1, 1)
                try:
                    exponent = sp.Integer(int(sp.simplify(exponent)))
                except (TypeError, ValueError) as exc:
                    raise Unsupported("non-integer exponent") from exc
            else:
                raise Unsupported("non-integer exponent")
        b, e = residue(base, variable, value, modulus), int(exponent)
        if e >= 0:
            return pow(b, e, modulus)
        return _inverse(pow(b, -e, modulus), modulus)
    raise Unsupported(f"unsupported operation {type(expr).__name__}")


def _inverse(value: int, modulus: int) -> int:
    try:
        return pow(value, -1, modulus)
    except ValueError as exc:
        raise Undefined(f"{value} is not invertible modulo {modulus}") from exc


def check_congruence(lhs: str, rhs: str, variable: str | None, modulus: int, domain: Domain | None, *,
                     max_work: int | None = None) -> Result:
    """For every x in the domain where both sides are defined: lhs ≡ rhs (mod modulus). `variable` None = a numeric
    claim (no domain). Raises Unsupported (WorkLimit) when the claim is over the limits."""
    _check_modulus(modulus)
    if variable and not domain:
        raise Unsupported("a claim with a variable needs a domain")
    left, right = parse_expression(lhs, variable), parse_expression(rhs, variable)
    symbol = sp.Symbol(variable) if variable else None
    points = domain.values if (variable and domain) else (0,)
    work = _charge(len(points), (left, right), max_work)
    checked = undefined = failures = 0
    first: dict[str, Any] = {}
    for x in points:
        try:
            a, b = residue(left, symbol, x, modulus), residue(right, symbol, x, modulus)
        except Undefined:
            undefined += 1
            continue
        checked += 1
        if a != b:
            failures += 1
            if not first:
                first = {"x": x, "lhs": a, "rhs": b} if variable else {"lhs": a, "rhs": b}
    scope = f"{len(points)} giá trị của ${variable}$" if variable else "số cụ thể"
    if failures:
        return Result("refuted", f"Sai: kiểm tra đủ {scope}, sai ở {failures} giá trị.", checked, undefined,
                      failures, {**first, "modulus": modulus}, work)
    if checked == 0:
        return Result("inconclusive", "Không giá trị nào của miền làm hai vế xác định.", 0, undefined, work=work)
    note = f" ({undefined} giá trị làm một vế không xác định)" if undefined else ""
    return Result("confirmed", f"Đúng: kiểm tra đủ {scope}{note}.", checked, undefined, work=work)


def check_permutation(mapping: str, variable: str, modulus: int, domain: Domain, *,
                      max_work: int | None = None) -> Result:
    """x ↦ mapping (mod modulus) is a bijection of the residue set `domain` onto itself. Same limits as congruences
    (the whole domain is charged, although a refutation usually stops early)."""
    _check_modulus(modulus)
    f = parse_expression(mapping, variable)
    symbol = sp.Symbol(variable)
    residues = [x % modulus for x in domain.values]
    if len(set(residues)) != len(residues):
        raise Unsupported("domain repeats a residue")
    work = _charge(len(residues), (f,), max_work)
    allowed = set(residues)
    seen: dict[int, int] = {}
    for x in domain.values:
        try:
            y = residue(f, symbol, x, modulus)
        except Undefined:
            return Result("refuted", f"Không xác định tại ${variable} = {x}$.", len(seen), 1, 1,
                          {"x": x, "undefined": True, "modulus": modulus}, work)
        if y not in allowed:
            return Result("refuted", f"Ảnh của ${variable} = {x}$ là ${y}$, không thuộc miền.", len(seen) + 1, 0, 1,
                          {"x": x, "image": y, "modulus": modulus}, work)
        if y in seen:
            return Result("refuted", f"Không đơn ánh: ${variable} = {seen[y]}$ và ${variable} = {x}$ cùng cho ${y}$.",
                          len(seen) + 1, 0, 1, {"x1": seen[y], "x2": x, "image": y, "modulus": modulus}, work)
        seen[y] = x
    return Result("confirmed", f"Đúng: ánh xạ là hoán vị của {len(residues)} số dư (kiểm tra đủ).", len(seen),
                  work=work)


# --- registry adapters (app.tools.checks.REGISTRY, run in the sandbox) -----------------------------------------------

def _domain_from_payload(spec: dict[str, Any], modulus: int) -> Domain:
    kind = spec.get("kind")
    if kind == "range":
        return Domain.interval(int(spec["low"]), int(spec["high"]), int(spec.get("step", 1)))
    if kind == "residues":
        return Domain.residues(modulus, exclude=[int(v) for v in spec.get("exclude", [])])
    if kind == "units":
        return Domain.residues(modulus, units=True)
    raise Unsupported(f"unknown domain kind {kind!r}")


def _as_evidence(result: Result) -> dict[str, Any]:
    data = {"checked": result.checked, "undefined": result.undefined, "failures": result.failures, **result.witness}
    return {"outcome": result.outcome, "strength": result.strength, "detail": result.detail, "data": data}


def registry_congruence(p: dict[str, Any]) -> dict[str, Any]:
    """Payload: {variable?, modulus, domain?: {kind: range|residues|units, …}, lhs, rhs}."""
    try:
        modulus = int(p["modulus"])
        variable = p.get("variable")
        domain = _domain_from_payload(p["domain"], modulus) if variable else None
        return _as_evidence(check_congruence(p["lhs"], p["rhs"], variable, modulus, domain))
    except (Unsupported, KeyError, TypeError, ValueError) as exc:
        return {"outcome": "inconclusive", "strength": "none", "detail": f"Không kiểm tra được: {exc}", "data": None}


def registry_permutation(p: dict[str, Any]) -> dict[str, Any]:
    """Payload: {variable, modulus, domain: {kind: …}, map}."""
    try:
        modulus = int(p["modulus"])
        return _as_evidence(check_permutation(p["map"], p["variable"], modulus,
                                              _domain_from_payload(p["domain"], modulus)))
    except (Unsupported, KeyError, TypeError, ValueError) as exc:
        return {"outcome": "inconclusive", "strength": "none", "detail": f"Không kiểm tra được: {exc}", "data": None}
