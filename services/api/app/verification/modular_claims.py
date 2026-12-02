"""Deterministic checks of the finite modular claims WRITTEN IN a solution's steps (no model involved).

Seen in saved evidence (2026-11-29, a number-theory item modulo 107): one lesson stated
"với mọi $x \\in \\{2, 3, \\dots, 106\\}$, ta có $P(x) \\equiv -x^{-1} \\pmod{107}$" after deriving
"$x^7 \\equiv x^{-1} \\pmod{107}$" — both false for 104 of their residues — and the examiner missed it; another
lesson asserted that $x \\mapsto x^7$ is a bijection of $\\mathbb{Z}_{107}^{*}$ (true) with no argument for it.

What is read, and how strictly:
- EXPLICIT claims: a congruence with one variable whose sentence states the domain ("với mọi $x \\in D$", "Với
  $x \\not\\equiv c \\pmod{m}$, …", "$x$ không chia hết cho $m$"), a congruence between numbers only, or a
  permutation claim ("ánh xạ $x \\mapsto f$ là (một) song ánh/hoán vị trên $D$", "$f: D \\to D$ xác định bởi
  $f(x) \\equiv … \\pmod{m}$ là song ánh"). These are checked exhaustively over the stated domain
  (app/tools/modular.py); a refuted one is a DEFECT, which blocks acceptance like the examiner's errors.
- IMPLICIT claims: a congruence with one variable asserted without a stated quantifier ("Suy ra $x^7 \\equiv x^{-1}$
  …"). Its domain is the restriction written in the same step if any, else every residue where both sides are
  defined. A refutation is only a NOTE for the examiner (with the counterexample), never a defect: the intended
  quantifier is not written, so it is not certain.
- A permutation claim with no argument for it in the same part (no step deriving $a \\equiv b$ from
  $f(a) \\equiv f(b)$, no table of cases) gets a JUSTIFICATION NOTE for the examiner. Whether the stated reason is
  acceptable is the examiner's judgement; this module never decides that an explanation is complete.
- Skipped, and counted as unsupported: hypotheses ("Giả sử", "Nếu"), goals ("Ta chứng minh", "cần chứng minh"),
  equations or conditions under discussion ("phương trình … có nghiệm", "Để …, ta cần", "chỉ khi", "sao cho"),
  retracted guesses ("…?", "sai", "không đúng"), several variables, unknown symbols or functions, sums/products/
  factorials, set-builder notation, a modulus that is not written in the claim, anything the parser refuses.
A confirmed claim never raises a verification status: the answer's status still comes only from verdict.py.

Malformed input is refused, never repaired: a range must have a positive step and integer endpoints within
_MAX_DIGITS digits; a modulus that is WRITTEN must itself be valid (2 … MAX_MODULUS) — an invalid one (0, 1, too
large) makes that claim unsupported and is never replaced by another modulus from the sentence. Missing (not written)
and invalid (written) are different cases throughout.

Bounded work: claims are charged their estimated cost (app/tools/modular.py, points × expression size) against
MAX_SOLUTION_WORK; a claim over what is left is skipped ("work limit"), never partly checked. In the app the whole
analysis runs in a killable child process under a wall-clock deadline (`analyse_bounded`); checks completed before a
timeout are kept (a completed refutation still blocks), the rest is reported as not checked.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from itertools import pairwise
from typing import Any

import sympy as sp

from ..solvers.schemas import ModelSolution
from ..tools.modular import (
    MAX_DOMAIN,
    MAX_MODULUS,
    Domain,
    Result,
    Unsupported,
    WorkLimit,
    check_congruence,
    check_permutation,
    parse_expression,
)

DEFECT_MARKER = "Kiểm tra đủ theo modulo cho thấy khẳng định sai"
MAX_CLAIMS = 60  # per solution; the rest are counted as unsupported (bounded work)
MAX_NOTES = 6
# Total estimated work per solution (modular.py units: ≈2.7·10⁶ per second on the dev machine, so ≈1.1 s). The 58
# saved solutions scanned on 2026-11-29/30 needed at most ≈60 000 in total.
MAX_SOLUTION_WORK = 3_000_000
_MAX_DIGITS = 18  # integers read from the text (range ends, residues, moduli); longer ones are unsupported


class MalformedRange(Unsupported):
    """A range or set written inconsistently ({1, 1, …, 3}, {1, 3, …, 8}, {1, 1, 2}): malformed, not merely
    notation this module does not read."""


class ContradictoryRestrictions(Unsupported):
    """The restrictions stated so far leave no value (they belong to different cases)."""


class UnreadableRestriction(Unsupported):
    """A restriction of the claim's variable stated earlier in the part cannot be read."""


class InvalidModulus(Unsupported):
    """A modulus is written but is not a valid one (0, 1, or over MAX_MODULUS). Never replaced by another."""


def _int(text: str, what: str) -> int:
    digits = text.strip().lstrip("-")
    if not digits.isdigit() or len(digits) > _MAX_DIGITS:
        raise Unsupported(f"{what} is not a readable integer")
    return int(text)

_MATH = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$", re.S)
_MOD = re.compile(r"\\[pb]mod\s*\{\s*(\d+)\s*\}|\\[pb]mod\s+(\d+)|\(\s*\\?(?:text\{)?mod\}?\s*(\d+)\s*\)"
                  r"|\\mod\s*\{?\s*(\d+)\s*\}?")
_HYPOTHESIS = re.compile(r"\b(giả sử|nếu|giả thiết|ta chứng minh|cần chứng minh|phải chứng minh|chứng minh rằng|"
                         r"gọi|đặt|lấy|chọn|xét|khi)\b", re.IGNORECASE)
_CASE = re.compile(r"^\s*([a-z])\s*\\equiv\s*(-?\d+)\s*$")
# An equation or condition being discussed, not asserted: "phương trình $x^7 \\equiv 1$ có bao nhiêu nghiệm",
# "Để $P(x) \\equiv 0$, ta cần …", "… chỉ khi …", "có $x$ sao cho …" (seen in saved evidence, 2026-11-29).
_CONDITION = re.compile(r"\b(phương trình|nghiệm|để|chỉ khi|sao cho|thỏa mãn|thoả mãn|tồn tại|cần|làm)\b",
                        re.IGNORECASE)
_RETRACTION = re.compile(r"\?|\b(sai|không đúng|không phải|vô lý)\b", re.IGNORECASE)
_FORALL = re.compile(r"(với mọi|mọi|\\forall|∀)", re.IGNORECASE)
_LEADING_VOI = re.compile(r"^\s*(?:vậy|khi đó|do đó)?\s*,?\s*với\s*$", re.IGNORECASE)
_PERMUTATION_WORD = re.compile(r"\b(song ánh|hoán vị|đơn ánh)\b", re.IGNORECASE)
_UNSUPPORTED_TEX = ("\\prod", "\\sum", "\\mid", "\\setminus", "\\dots", "\\cdots", "\\ldots", "!", "\\text",
                    "\\mathbb", "\\in", "\\le", "\\ge", "\\lt", "\\gt", "<", ">", "\\neq", "\\ne ", "\\approx",
                    "\\Rightarrow", "\\Leftrightarrow", "\\to", "\\mapsto", "\\binom", "\\sqrt", "\\lfloor", "|")


# --- LaTeX → whitelisted ASCII (app/tools/expr.py syntax) ------------------------------------------------------------

def _frac(text: str) -> str:
    """\\frac{A}{B} (also \\dfrac, \\tfrac, nested) → ((A)/(B))."""
    out, i = [], 0
    pattern = re.compile(r"\\[dt]?frac\s*")
    while True:
        match = pattern.search(text, i)
        if not match:
            out.append(text[i:])
            return "".join(out)
        out.append(text[i:match.start()])
        j = match.end()
        groups = []
        for _ in range(2):
            if j >= len(text) or text[j] != "{":
                raise Unsupported("\\frac without braces")
            depth, k = 0, j
            while k < len(text):
                depth += {"{": 1, "}": -1}.get(text[k], 0)
                if depth == 0:
                    break
                k += 1
            if depth != 0:
                raise Unsupported("unbalanced braces")
            groups.append(_frac(text[j + 1:k]))
            j = k + 1
        out.append(f"(({groups[0]})/({groups[1]}))")
        i = j


def to_ascii(latex: str) -> str:
    text = latex.replace("−", "-")
    text = re.sub(r"\\left|\\right|\\displaystyle|\\[,;!:]|\\quad|\\qquad|~", " ", text)
    for token in _UNSUPPORTED_TEX:
        if token in text:
            raise Unsupported(f"unsupported notation {token.strip()}")
    text = _frac(text)
    text = re.sub(r"\\(?:cdot|times)", "*", text)
    if "\\" in text:
        raise Unsupported(f"unsupported command {re.search(r'\\\\[A-Za-z]+', text) or text}")
    text = text.replace("{", "(").replace("}", ")").replace("[", "(").replace("]", ")")
    # Implicit products the parser does not accept: x(x-1), )(, )x, )2.
    text = re.sub(r"(?<=[A-Za-z0-9)])\s*\(", "*(", text)
    text = re.sub(r"\)\s*(?=[A-Za-z0-9])", ")*", text)
    text = re.sub(r"(?<=\^)\s*\*\(", "(", text)  # x^*( from the rule above → x^(
    return " ".join(text.split())


# --- reading a step ------------------------------------------------------------------------------------------------

@dataclass
class _Sentence:
    text: str  # words only (math replaced by ⟨k⟩ placeholders)
    math: list[str]  # the math segments, in order


def _sentences(step: str) -> list[_Sentence]:
    """Split on . ; : outside math."""
    pieces: list[_Sentence] = [_Sentence("", [])]
    last = 0
    for match in _MATH.finditer(step):
        _add_words(pieces, step[last:match.start()])
        segment = match.group(1) or match.group(2) or ""
        pieces[-1].text += f"⟨{len(pieces[-1].math)}⟩"
        pieces[-1].math.append(segment)
        last = match.end()
    _add_words(pieces, step[last:])
    return [p for p in pieces if p.math]


def _add_words(pieces: list[_Sentence], words: str) -> None:
    parts = re.split(r"(?<=[.;:])\s+|(?<=[.;:])$", words)
    pieces[-1].text += parts[0]
    for part in parts[1:]:
        pieces.append(_Sentence(part, []))


def _modulus(segment: str) -> tuple[str, int | None]:
    """(segment without its modulus, the modulus). None = no modulus written. A modulus that IS written but invalid
    (0, 1, too many digits, > MAX_MODULUS) raises InvalidModulus: absent and invalid are never conflated."""
    match = _MOD.search(segment)
    if not match:
        return segment, None
    written = next(g for g in match.groups() if g is not None)
    digits = written.lstrip("0") or "0"
    if len(digits) > len(str(MAX_MODULUS)) or not 2 <= int(digits) <= MAX_MODULUS:
        raise InvalidModulus(f"invalid modulus {written[:12]}")
    return segment[:match.start()] + segment[match.end():], int(digits)


_DEF = re.compile(r"^\s*([A-Za-z])\s*\(\s*([a-z])\s*\)\s*=\s*(.+?)\s*$", re.S)


def _definitions(steps: list[str]) -> dict[str, tuple[str, str]]:
    """Named functions defined in the part: P(x) = <explicit expression> (first readable definition wins)."""
    found: dict[str, tuple[str, str]] = {}
    for step in steps:
        for match in _MATH.finditer(step):
            segment = match.group(1) or match.group(2) or ""
            if "\\equiv" in segment:
                continue
            definition = _DEF.match(segment)
            if not definition or definition.group(1) in found or "=" in definition.group(3):
                continue
            name, variable, body = definition.groups()
            try:
                found[name] = (variable, to_ascii(body))
            except Unsupported:
                continue
    return found


_NAMING = re.compile(r"\b(gọi|đặt|cho|kí hiệu|ký hiệu)\s*$", re.IGNORECASE)


def _constants(steps: list[str]) -> set[str]:
    """Letters the part NAMES as a specific value: "Gọi $p = 107$", "Đặt $z = y \\cdot u$". ("Với $x = 1$" is a case
    of the variable, not a name.) Uppercase letters are always treated as named quantities (T, P, S, …)."""
    found: set[str] = set()
    for step in steps:
        for sentence in _sentences(step):
            words = re.split(r"⟨\d+⟩", sentence.text)
            for k, segment in enumerate(sentence.math):
                named = re.match(r"^\s*([A-Za-z])\s*(?:=|:=)(?!=)", segment)
                if named and _NAMING.search(words[k]):
                    found.add(named.group(1))
    return found


def _substitute(text: str, definitions: dict[str, tuple[str, str]]) -> str:
    """P(arg) → (body with the variable replaced by (arg)); text is already ASCII."""
    for name, (variable, body) in definitions.items():
        pattern = re.compile(rf"(?<![A-Za-z]){name}\*?\(([^()]*)\)")

        def expand(match: re.Match[str], v: str = variable, b: str = body) -> str:
            return "(" + re.sub(rf"\b{v}\b", f"({match.group(1)})", b) + ")"

        text = pattern.sub(expand, text)
    return text


def _variables(ascii_text: str) -> set[str]:
    return set(re.findall(r"(?<![A-Za-z])[A-Za-z](?![A-Za-z(])", ascii_text))


# --- domains -------------------------------------------------------------------------------------------------------

_SET = re.compile(r"\\\{(.*?)\\\}")
_ZSTAR = re.compile(r"\\mathbb\s*\{?\s*Z\s*\}?\s*_\s*\{?\s*(\d+)\s*\}?\s*\^\s*\{?\s*\*\s*\}?")


def _set_domain(body: str) -> Domain:
    items = [i.strip() for i in body.split(",")]
    dots = [k for k, item in enumerate(items) if item in ("\\dots", "\\ldots", "\\cdots", "...")]
    if not dots:
        if len(items) > MAX_DOMAIN or not all(re.fullmatch(r"-?\d+", i) for i in items):
            raise Unsupported("set with non-integer elements")
        values = [_int(i, "set element") for i in items]
        if len(set(values)) != len(values):
            raise MalformedRange("set repeats an element")
        return Domain(tuple(values), "{" + ", ".join(items) + "}")
    if len(dots) != 1 or dots[0] in (0, len(items) - 1):
        raise Unsupported("unreadable range")
    head, tail = items[:dots[0]], items[dots[0] + 1:]
    if len(tail) != 1 or not all(re.fullmatch(r"-?\d+", i) for i in head + tail):
        raise Unsupported("range endpoints are not integers")
    # Structure first, arithmetic after: the step must be positive and the written terms consistent with it.
    numbers = [_int(i, "range term") for i in head]
    low, high = numbers[0], _int(tail[0], "range end")
    step = numbers[1] - low if len(numbers) > 1 else 1
    if step <= 0:
        raise MalformedRange("range step is not positive")
    if any(numbers[k] != low + k * step for k in range(len(numbers))):
        raise MalformedRange("inconsistent range")
    if high < numbers[-1] or (high - low) % step:
        raise MalformedRange("range end inconsistent with its step")
    return Domain.interval(low, high, step, description=f"{{{low}, …, {high}}}" if step == 1
                           else f"{{{low}, {low + step}, …, {high}}}")


def _domain_from_segment(segment: str, variable: str, modulus: int | None) -> Domain | None:
    """`x \\in {…}`, `x \\in ℤ*_m`, `x \\not\\equiv c (mod m)`. None = this segment does not restrict the variable."""
    seg = segment.strip()
    if not re.match(rf"^{variable}\b", seg):
        return None
    rest = seg[len(variable):].strip()
    if rest.startswith("\\in"):
        target = rest[3:].strip()
        star = _ZSTAR.fullmatch(target)
        if star:
            m = _int(star.group(1), "modulus")
            if modulus is not None and m != modulus:
                raise Unsupported("domain modulus differs from the claim's")
            return Domain.residues(m, units=True, description=f"ℤ*_{m}")
        braces = _SET.fullmatch(target)
        if braces:
            return _set_domain(braces.group(1))
        raise Unsupported("unreadable domain")
    body, m_case = _modulus(seg)
    case = _CASE.match(body)
    if case and case.group(1) == variable:
        # A written case modulus is used as written (an invalid one has already raised); only a missing one falls
        # back to the claim's modulus.
        return _case_domain(variable, _int(case.group(2), "residue"), m_case if m_case is not None else modulus,
                            modulus)
    if rest.startswith("\\not\\equiv") or rest.startswith("\\not \\equiv"):
        body, written = _modulus(rest.split("equiv", 1)[1])
        restriction = written if written is not None else modulus
        if restriction is None or not re.fullmatch(r"\s*-?\d+\s*", body):
            raise Unsupported("unreadable restriction")
        if modulus is not None and restriction != modulus:
            raise Unsupported("restriction modulus differs from the claim's")
        c, m = _int(body, "residue"), restriction
        return Domain.residues(m, exclude=[c], description=f"${variable} \\not\\equiv {c} \\pmod{{{m}}}$")
    return None


def _case_domain(variable: str, c: int, case_modulus: int | None, modulus: int | None) -> Domain:
    """`x ≡ c (mod k)` as the domain of a claim modulo M: the residues of M in that class (k | M or M | k)."""
    if case_modulus is None or modulus is None:
        raise Unsupported("case condition without modulus")
    if not (2 <= case_modulus <= MAX_MODULUS and 2 <= modulus <= MAX_MODULUS):
        raise InvalidModulus("invalid modulus in a case condition")
    if modulus > MAX_DOMAIN:
        raise Unsupported(f"domain too large ({modulus} > {MAX_DOMAIN})")
    if modulus % case_modulus == 0:
        values = tuple(r for r in range(modulus) if r % case_modulus == c % case_modulus)
    elif case_modulus % modulus == 0:
        values = (c % modulus,)
    else:
        raise Unsupported("case modulus incompatible with the claim's")
    return Domain(values, f"${variable} \\equiv {c} \\pmod{{{case_modulus}}}$")


def _explicit_domain(sentence: _Sentence, index: int, variable: str, modulus: int) -> Domain | None:
    """The domain the sentence itself states for the claim at math segment `index`, or None if it states none."""
    words = re.split(r"⟨\d+⟩", sentence.text)
    for k, segment in enumerate(sentence.math):
        if k == index:
            continue
        before = words[k]
        quantified = bool(_FORALL.search(before)) or (k == 0 and bool(_LEADING_VOI.match(before)))
        if not quantified:
            continue
        domain = _domain_from_segment(segment, variable, modulus)
        if domain is not None:
            return domain
        if segment.strip() == variable:
            after = words[k + 1] if k + 1 < len(words) else ""
            if re.match(r"\s*không chia hết cho\s*$", after) and k + 1 < len(sentence.math) \
                    and sentence.math[k + 1].strip() == str(modulus):
                return Domain.residues(modulus, exclude=[0], description=f"${variable}$ không chia hết cho {modulus}")
            return Domain.residues(modulus, description=f"mọi ${variable}$")
    return None


def _restrictions(steps: list[str], variable: str, modulus: int) -> Domain | None:
    """Every restriction the part has stated for the variable so far (x ∈ D, x ≢ c, x ≡ c, "x không chia hết cho m"),
    intersected: the reading of an implicit claim that is most favourable to the solution."""
    sets: list[set[int]] = []
    names: list[str] = []
    for step in steps:
        for sentence in _sentences(step):
            words = re.split(r"⟨\d+⟩", sentence.text)
            for k, segment in enumerate(sentence.math):
                domain = None
                try:
                    unmod = _MOD.sub("", segment, 1)
                    claim = "\\equiv" in segment and "\\not" not in segment and not _CASE.match(unmod)
                    if not claim:  # a restriction (x ∈ D, x ≢ c, the case x ≡ c), not another claim
                        domain = _domain_from_segment(segment, variable, modulus)
                except (InvalidModulus, MalformedRange) as exc:
                    # A MALFORMED restriction of this variable (invalid written modulus, inconsistent range): the
                    # intended domain is unknown, so the implicit claim is not read at all — never over a wider
                    # domain than the solution meant.
                    raise UnreadableRestriction(str(exc)) from exc
                except Unsupported:
                    domain = None  # notation not read (e.g. a symbolic modulus): as before, the others still apply
                if domain is None and segment.strip() == variable and k + 1 < len(sentence.math) and \
                        re.match(r"\s*không chia hết cho\s*$", words[k + 1]) and \
                        sentence.math[k + 1].strip() == str(modulus):
                    domain = Domain.residues(modulus, exclude=[0], description=f"${variable}$ không chia hết cho "
                                             f"{modulus}")
                if domain is not None:
                    sets.append({v % modulus for v in domain.values})
                    names.append(domain.description)
    if not sets:
        return None
    values = set.intersection(*sets)
    if not values:  # e.g. "x ≢ 1" in one case and "x ≡ 1" in another: no single reading of the claim
        raise ContradictoryRestrictions("no value satisfies every stated restriction")
    return Domain(tuple(sorted(values)), " và ".join(dict.fromkeys(names)))


# --- claims --------------------------------------------------------------------------------------------------------

@dataclass
class ClaimCheck:
    part: str
    step: int
    kind: str  # "congruence" | "permutation"
    explicit: bool  # quantifier/domain stated (or a numeric claim): a refutation is a defect
    claim: str  # the claim as written (LaTeX)
    modulus: int
    domain: str | None
    outcome: str
    detail: str
    checked: int
    failures: int
    witness: dict[str, Any] = field(default_factory=dict)
    justified: bool | None = None  # permutation claims: an argument for it appears in the part
    reason_given: str | None = None


@dataclass
class Analysis:
    checks: list[ClaimCheck] = field(default_factory=list)
    unsupported: dict[str, int] = field(default_factory=dict)
    # "complete": every sentence was read (claims may still be skipped, counted in `unsupported`); "timeout": the
    # deadline stopped the work, `checks` holds what finished before it; "error": the checker process failed. Only
    # "complete" means the claims not listed were looked at — and even then nothing here says the lesson is valid.
    status: str = "complete"
    detail: str = ""
    work_used: int = 0
    seconds: float | None = None

    @property
    def work_left(self) -> int:
        return max(0, MAX_SOLUTION_WORK - self.work_used)

    def skip(self, reason: str) -> None:
        self.unsupported[reason] = self.unsupported.get(reason, 0) + 1

    def add(self, check: ClaimCheck) -> ClaimCheck:
        self.checks.append(check)
        return check

    def record(self) -> dict[str, Any]:
        return {"status": self.status, "detail": self.detail, "seconds": self.seconds, "work_used": self.work_used,
                "checks": [asdict(c) for c in self.checks], "unsupported": self.unsupported}


def _where(part: str, step: int) -> str:
    return f"{f'ý {part} ' if part else ''}bước {step}"


def _congruences(analysis: Analysis, part: str, index: int, prior_steps: list[str], sentence: _Sentence,
                 definitions: dict[str, tuple[str, str]], constants: set[str]) -> Iterator[ClaimCheck]:
    words = sentence.text
    if _HYPOTHESIS.search(words):
        analysis.skip("hypothesis or goal")
        return
    if _CONDITION.search(words):
        analysis.skip("equation or condition")
        return
    for k, raw in enumerate(sentence.math):
        if "\\equiv" not in raw or "\\not" in raw:
            continue
        if _RETRACTION.search(re.split(r"⟨\d+⟩", words)[k + 1] if k + 1 < len(re.split(r"⟨\d+⟩", words)) else ""):
            analysis.skip("retracted")
            continue
        try:
            body, modulus = _modulus(raw)
        except InvalidModulus:
            analysis.skip("invalid modulus")
            continue
        if modulus is None:
            analysis.skip("no modulus in the claim")
            continue
        if _CASE.match(body):
            continue  # "x ≡ c (mod m)": a case condition, not a claim
        sides = [s for s in re.split(r"\\equiv|(?<![<>!\\])=", body)]
        if len(sides) < 2:
            continue
        converted: list[str | None] = []
        for side in sides:
            try:
                converted.append(_substitute(to_ascii(side), definitions))
            except Unsupported:
                converted.append(None)
        for (a, b), (left_tex, right_tex) in zip(pairwise(converted), pairwise(sides), strict=True):
            if len(analysis.checks) >= MAX_CLAIMS:
                analysis.skip("claim limit")
                return
            if a is None or b is None:
                analysis.skip("unsupported notation")
                continue
            names = _variables(a) | _variables(b)
            if len(names) > 1:
                analysis.skip("several variables")
                continue
            variable = next(iter(names)) if names else None
            if variable is not None and (variable.isupper() or variable in constants):
                analysis.skip("names a specific quantity")
                continue
            claim_tex = f"{left_tex.strip()} \\equiv {right_tex.strip()} \\pmod{{{modulus}}}"
            try:
                if variable is None:
                    domain, explicit = None, True
                    result = check_congruence(a, b, None, modulus, None, max_work=analysis.work_left)
                else:
                    try:
                        domain = _explicit_domain(sentence, k, variable, modulus)
                    except (InvalidModulus, WorkLimit):
                        raise
                    except Unsupported:
                        analysis.skip("unreadable domain")  # stated but malformed: never read as another domain
                        continue
                    explicit = domain is not None
                    if domain is None:
                        domain = _restrictions(prior_steps, variable, modulus) or Domain.residues(
                            modulus, description="mọi số dư làm hai vế xác định")
                    result = check_congruence(a, b, variable, modulus, domain, max_work=analysis.work_left)
            except UnreadableRestriction:
                analysis.skip("unreadable restriction")
                continue
            except ContradictoryRestrictions:
                analysis.skip("contradictory restrictions")
                continue
            except InvalidModulus:
                analysis.skip("invalid modulus")
                continue
            except WorkLimit:
                analysis.skip("work limit")
                continue
            except Unsupported:
                analysis.skip("unsupported expression")
                continue
            analysis.work_used += result.work
            yield analysis.add(_check(part, index, "congruence", explicit, claim_tex, modulus, domain, result))


def _check(part: str, step: int, kind: str, explicit: bool, claim: str, modulus: int, domain: Domain | None,
           result: Result) -> ClaimCheck:
    return ClaimCheck(part, step, kind, explicit, claim, modulus, domain.description if domain else None,
                      result.outcome, result.detail, result.checked, result.failures, dict(result.witness))


_MAPSTO = re.compile(r"^\s*(?:[A-Za-z]\s*:\s*)?([a-z])\s*\\mapsto\s*(.+?)\s*$", re.S)
_SIGNATURE = re.compile(r"^\s*([A-Za-z])\s*:\s*(.+?)\s*\\to\s*(.+?)\s*$", re.S)


def _permutations(analysis: Analysis, part: str, index: int, sentence: _Sentence,
                  steps: list[str]) -> Iterator[ClaimCheck]:
    if not _PERMUTATION_WORD.search(sentence.text) or _HYPOTHESIS.search(sentence.text):
        return
    if len(analysis.checks) >= MAX_CLAIMS:
        analysis.skip("claim limit")
        return
    words = re.split(r"⟨\d+⟩", sentence.text)
    variable = mapping = None
    domain_tex: str | None = None
    written: set[int] = set()  # every modulus written in the sentence: one valid value, or the claim is skipped
    for k, segment in enumerate(sentence.math):
        try:
            body, m = _modulus(segment)
        except InvalidModulus:
            analysis.skip("invalid modulus")
            return
        if m is not None:
            written.add(m)
        mapsto = _MAPSTO.match(body)
        if mapsto:
            variable, mapping = mapsto.group(1), mapsto.group(2)
        signature = _SIGNATURE.match(body)
        if signature and signature.group(2).strip() == signature.group(3).strip():
            domain_tex = signature.group(2).strip()
        definition = re.match(r"^\s*[A-Za-z]\s*\(\s*([a-z])\s*\)\s*\\equiv\s*(.+?)\s*$", body, re.S)
        if definition and mapping is None:
            variable, mapping = definition.group(1), definition.group(2)
        if domain_tex is None and re.search(r"(trên|của)\s*(tập)?\s*$", words[k]) and not mapsto:
            domain_tex = segment.strip()
    if variable is None or mapping is None or domain_tex is None:
        analysis.skip("unreadable permutation claim")
        return
    if len(written) > 1:
        analysis.skip("several moduli")
        return
    modulus = next(iter(written)) if written else None
    try:
        star = _ZSTAR.fullmatch(domain_tex)
        if star:
            m = _int(star.group(1), "modulus")
            if modulus is not None and modulus != m:
                raise Unsupported("modulus mismatch")
            modulus, domain = m, Domain.residues(m, units=True, description=f"ℤ*_{m}")
        else:
            braces = _SET.fullmatch(domain_tex)
            if not braces or modulus is None:
                raise Unsupported("unreadable domain or modulus")
            domain = _set_domain(braces.group(1))
        f = to_ascii(mapping)
        result = check_permutation(f, variable, modulus, domain, max_work=analysis.work_left)
    except WorkLimit:
        analysis.skip("work limit")
        return
    except Unsupported:
        analysis.skip("unsupported permutation claim")
        return
    analysis.work_used += result.work
    claim = f"${variable} \\mapsto {mapping.strip()}$ là song ánh trên {domain.description} (mod {modulus})"
    check = _check(part, index, "permutation", True, claim, modulus, domain, result)
    check.justified = _argued(f, variable, steps)
    # The reason as written: the whole sentence (the examiner judges it; nothing is inferred from it here).
    sentence_text = " ".join(_plain(sentence).split())
    check.reason_given = sentence_text[:240] + ("…" if len(sentence_text) > 240 else "")
    yield analysis.add(check)


def _plain(sentence: _Sentence) -> str:
    return re.sub(r"⟨(\d+)⟩", lambda m: f"${sentence.math[int(m.group(1))]}$", sentence.text)


def _argued(f: str, variable: str, steps: list[str]) -> bool:
    """Does the part contain an argument for injectivity: a congruence f(a) ≡ f(b) between two distinct letters, or
    a table of cases? (Presence only: whether the argument is right is the examiner's call.)"""
    if any("\\begin{array}" in s for s in steps):
        return True
    x = sp.Symbol(variable)
    try:
        base = parse_expression(f, variable)
    except Unsupported:
        return False
    for step in steps:
        for match in _MATH.finditer(step):
            segment = _MOD.sub("", match.group(1) or match.group(2) or "", 1)  # presence of an argument only
            if "\\equiv" not in segment:
                continue
            sides = re.split(r"\\equiv", segment)
            for a_tex, b_tex in pairwise(sides):
                try:
                    a, b = to_ascii(a_tex), to_ascii(b_tex)
                except Unsupported:
                    continue
                va, vb = _variables(a), _variables(b)
                if len(va) != 1 or len(vb) != 1 or va == vb:
                    continue
                (u,), (v,) = tuple(va), tuple(vb)
                try:
                    ea, eb = sp.sympify(parse_expression(a, u)), sp.sympify(parse_expression(b, v))
                    fa, fb = sp.sympify(base).subs(x, sp.Symbol(u)), sp.sympify(base).subs(x, sp.Symbol(v))
                except (Unsupported, sp.SympifyError, TypeError):
                    continue
                if sp.simplify(ea - fa) == 0 and sp.simplify(eb - fb) == 0:
                    return True
    return False


def iter_analysis(solution: ModelSolution, analysis: Analysis | None = None) -> Iterator[ClaimCheck]:
    """Read the solution, yielding each completed check as soon as it is known (so a deadline that stops the work
    later keeps it). Skips are counted in `analysis.unsupported`. An unexpected failure on one sentence is counted
    ("checker error: …") and the reading goes on; it never becomes a confirmed claim."""
    analysis = analysis if analysis is not None else Analysis()
    for part in solution.parts:
        definitions = _definitions(part.steps)
        constants = _constants(part.steps)
        for index, step in enumerate(part.steps, start=1):
            for sentence in _sentences(step):
                yield from _guarded(analysis, _congruences(analysis, part.label, index, part.steps[:index], sentence,
                                                           definitions, constants))
                yield from _guarded(analysis, _permutations(analysis, part.label, index, sentence, part.steps))


def _guarded(analysis: Analysis, checks: Iterator[ClaimCheck]) -> Iterator[ClaimCheck]:
    try:
        yield from checks
    except Unsupported:
        analysis.skip("unsupported")
    except Exception as exc:  # a checker bug must not abort the solve; it is counted, never confirmed
        analysis.skip(f"checker error: {type(exc).__name__}")


def analyse(solution: ModelSolution) -> Analysis:
    """In-process analysis, bounded in work but not in wall time (tests, offline scripts). The app uses
    `analyse_bounded`."""
    analysis = Analysis()
    for _ in iter_analysis(solution, analysis):
        pass
    return analysis


# --- bounded execution (the app's only entry point) ------------------------------------------------------------------

# Total wall-clock deadline per solution: slot wait + child start + extraction, parsing, SymPy, enumeration, checking.
# Offline timings (2026-11-30, dev machine): the 58 saved solutions take 1–25 ms of analysis each; a warm child start
# is ≈30–60 ms; MAX_SOLUTION_WORK is ≈1.1 s of evaluation. 4 s leaves room for a cold forkserver and a loaded machine.
DEADLINE_SECONDS = 4.0


def stream_analysis(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Runs in the sandbox child (app/tools/sandbox.py STREAMS): each completed check is sent as soon as it is known,
    then the final counts."""
    solution = ModelSolution.model_validate(payload["solution"])
    analysis = Analysis()
    for check in iter_analysis(solution, analysis):
        yield {"check": asdict(check), "unsupported": dict(analysis.unsupported), "work_used": analysis.work_used}
    yield {"final": True, "unsupported": dict(analysis.unsupported), "work_used": analysis.work_used}


async def analyse_bounded(solution: ModelSolution, deadline_seconds: float | None = None) -> Analysis:
    """The whole analysis in a killable child process under one deadline. Never raises for checker problems: a
    timeout or failure gives status "timeout"/"error" with the checks completed before it (a completed refutation
    still counts); what was not reached is NOT checked — never confirmed. Cancellation propagates (child killed)."""
    from ..tools import sandbox  # local: the child process imports this module

    deadline = DEADLINE_SECONDS if deadline_seconds is None else deadline_seconds
    outcome = await sandbox.run_stream("modular_analysis", {"solution": solution.model_dump(mode="json")}, deadline)
    analysis = Analysis(seconds=outcome.seconds)
    final = False
    for item in outcome.items:
        if "check" in item:
            analysis.checks.append(ClaimCheck(**item["check"]))
        analysis.unsupported = dict(item.get("unsupported", analysis.unsupported))
        analysis.work_used = int(item.get("work_used", analysis.work_used))
        final = final or bool(item.get("final"))
    if outcome.status == "complete" and final:
        analysis.status = "complete"
    elif outcome.status == "timeout":
        analysis.status, analysis.detail = "timeout", outcome.error or "deadline"
    else:
        analysis.status, analysis.detail = "error", outcome.error or "no final report from the checker"
    return analysis


# --- outputs -------------------------------------------------------------------------------------------------------

def _witness_text(check: ClaimCheck) -> str:
    w, m = check.witness, check.modulus
    if check.kind == "permutation":
        if "x1" in w:
            return f"${w['x1']}$ và ${w['x2']}$ cùng có ảnh ${w['image']} \\pmod{{{m}}}$"
        if w.get("undefined"):
            return f"không xác định tại ${w['x']}$"
        return f"ảnh của ${w['x']}$ là ${w['image']}$, ngoài miền"
    if "x" in w:
        return f"với $x = {w['x']}$: vế trái $\\equiv {w['lhs']}$, vế phải $\\equiv {w['rhs']} \\pmod{{{m}}}$"
    return f"vế trái $\\equiv {w['lhs']}$, vế phải $\\equiv {w['rhs']} \\pmod{{{m}}}$"


def defects(analysis: Analysis) -> list[str]:
    """Refuted EXPLICIT claims: certain errors, one defect each (they block acceptance). Kept whatever the analysis
    status: a refutation completed before a timeout is still a counterexample."""
    found = []
    for c in analysis.checks:
        if c.explicit and c.outcome == "refuted":
            scope = f" trên {c.domain}" if c.domain else ""
            share = f" (sai ở {c.failures}/{c.checked} giá trị)" if c.domain and c.kind == "congruence" else ""
            found.append(f"{DEFECT_MARKER} ({_where(c.part, c.step)}): ${c.claim}${scope} không đúng — "
                         f"{_witness_text(c)}{share}. Hãy sửa bước này và mọi bước dùng nó.")
    return found


INCOMPLETE_NOTE = ("Công cụ kiểm tra modulo đã dừng trước khi đọc hết lời giải ({why}): các khẳng định đồng dư còn "
                   "lại CHƯA được kiểm tra, không được coi là đúng.")


def examiner_notes(analysis: Analysis) -> list[str]:
    """Tool notes for the examiner: every refuted claim (explicit or not) with its counterexample, and every true
    permutation claim that has no argument in its part; when the analysis did not finish, a note saying so (so its
    silence is not read as "nothing false"). Never a verdict on the explanation."""
    notes: list[str] = []
    seen: set[str] = set()
    for c in analysis.checks:
        key = f"{c.kind}:{c.claim}"
        if key in seen:
            continue
        if c.outcome == "refuted":
            seen.add(key)
            if c.explicit:
                notes.append(f"{_where(c.part, c.step).capitalize()}: ${c.claim}$"
                             f"{f' trên {c.domain}' if c.domain else ''} là SAI — {_witness_text(c)}.")
            else:
                notes.append(f"{_where(c.part, c.step).capitalize()}: lời giải viết ${c.claim}$ mà không nêu rõ với "
                             f"giá trị nào. Nếu hiểu là với mọi giá trị trong {c.domain} thì khẳng định này SAI — "
                             f"{_witness_text(c)}. Hãy xét lời giải có dùng nó cho mọi giá trị không.")
        elif c.kind == "permutation" and c.outcome == "confirmed" and c.justified is False:
            seen.add(key)
            reason = f" Lý do được nêu: “{c.reason_given}”." if c.reason_given else ""
            notes.append(f"{_where(c.part, c.step).capitalize()}: khẳng định {c.claim} là ĐÚNG (kiểm tra đủ "
                         f"{c.checked} số dư), nhưng trong ý này không có lập luận chứng minh nó (không có bước suy ra "
                         f"$a \\equiv b$ từ ảnh bằng nhau, không có bảng các trường hợp).{reason} Hãy xét theo hướng "
                         "dẫn chấm đây có phải “gap” không.")
    if analysis.status != "complete":
        why = "quá thời gian" if analysis.status == "timeout" else "lỗi của công cụ"
        return [*notes[:MAX_NOTES - 1], INCOMPLETE_NOTE.format(why=why)]
    return notes[:MAX_NOTES]
