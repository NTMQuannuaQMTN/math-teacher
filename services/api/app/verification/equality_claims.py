"""Deterministic checks of the EQUALITIES written in a solution's steps (no model involved).

Seen in saved evidence (2026-11-30 examiner calibration, docs/math-agent/math-teacher-examiner-calibration-report.md):
a Vi-ét lesson wrote "$A = 3x_1x_2 + (x_1^2 + 2x_1x_2 + x_2^2) - x_1x_2$" for $A = x_1(3x_2 + x_1) + x_2^2$ (the
difference is $-x_1x_2 = -2$) and then the value 65/4 instead of 57/4. The examiner called it "correct" in all 4
judgements (2 rubrics × 2 repeats). Exact algebra settles such a step; a model reading it does not.

What is read (anything else is skipped and counted in `Analysis.unsupported`, never guessed):
- CHAINS `M0 = M1 = … = Mk` in the math of each step and of the final answer. Rows of cases/aligned/array are split;
  a chain breaks at any other relation (≤, ≠, ⇒, ⇔, …), a comma or semicolon, or words (\\text). Rows with
  congruences, divisibility or set membership are left to modular_claims.py. Each adjacent pair is one LINK (claim).
- MEMBERS go through a small LaTeX lexer into the whitelisted parser of app/tools/expr.py (model text is never
  evaluated as code): integers, letters with a short subscript, + − · / ^, \\frac, \\sqrt, parentheses, \\pi, Greek
  letters. Decimals and dotted numbers ("2,5", "1.000", "2.3" — ambiguous in Vietnamese), |…|, !, \\overline, angles,
  degrees, two capitals in a row (geometry), and functions not defined in the text make a member unreadable.
- NAMES: a capital or Greek letter defined as `A = expr` in the problem or first in the part (outside a case), a NEW
  letter after "Đặt/Gọi/Kí hiệu", and one-variable functions `P(x) = expr`. Later uses are replaced by the definition,
  so a later `A = e` is checked against what A is. Nothing is ever redefined: "Đặt $a = u + v$" for a letter already
  in use is a change of variable (a fact), not a definition.
- FACTS: equalities the solution asserts that are not identities (`x_1 + x_2 = \\frac{7}{2}`, `2x - 4 = 0`) and the
  problem's hypotheses ("Cho $a + b + c = 0$"). Held only inside their own step: case conditions ("Với $x = 2$",
  "Nếu $n = 0$:", "Thay $x = 1$ vào …", "TH1:", a premise before "⇒"), the value of a letter (`c = 25`, `x = b`: trials,
  cases, renamings, conclusions) and the value of a defined quantity of free variables ("$P = 8$" at a minimum). A new
  case label drops what earlier cases stated. Not used at all: sentences about equations or roots, goals, conditions
  ("để", "sao cho", "dấu bằng"), alternatives ("hoặc", "\\left["), equivalence rows ("⇔"), retractions.
- PROVENANCE (2026-12-01): every fact carries its source — "hypothesis" (the problem's), "case" (its step only),
  "substitution" ("Đặt …" of a letter in use), "assertion" (an equality the solution asserted and this module could not
  verify) or "equation" (never assumed). An assertion is an UNVERIFIED premise: a confirmation that used one is only
  "conditional" (a restatement never certifies itself, and nothing built on assertions is ever upgraded), and a
  refutation that used one is worded as a contradiction with those statements ("Nếu các đẳng thức đó đúng thì bước này
  sai"), never as unconditionally false. A link that is reported or refuted is never stored as a fact. Each check
  records the provenance of every premise it used (`LinkCheck.premises`, `conditional`).
- RESTRICTIONS: inequalities (<, >, ≤, ≥, ≠, "a, b, c > 0", "0 < x < 3"), memberships in ℕ, ℕ*, ℤ, ℚ, ℝ and domain words
  next to a bare list of letters ("$a,b,c$ là các số thực dương", "số nguyên", "không âm", "khác 0"), in the problem and
  in the solution (a case's inequalities hold in its step only). Anything not read exactly (|…|, other sets,
  congruences, primes, parity, "phân biệt", alternatives, unreadable members, roots of an equation, requested
  conditions, equations under discussion) makes its letters OPAQUE.
- DOMAIN GUARDS (2026-12-01): every member is parsed with the guards of what is WRITTEN, taken while each operation is
  built (app/tools/expr.py), before SymPy simplifies: denominators ≠ 0, radicands ≥ 0 (also for odd roots, whose
  SymPy value is not the real root), a variable exponent "unsupported" (opaque). They travel with provenance: a
  fact's guards restrict where it holds (kept when the equality simplifies to a tautology, "$\\frac{x-2}{x-2} = 1$"
  still says x ≠ 2); a definition's guards come with every use of the name and stand from then on; a chain's link
  carries the guards of every member of its chain, and their letters are searched even if no side contains them.
  Points fixed by the facts (`_in_domain`) count only where TRUSTED restrictions hold (the problem's hypotheses and
  domains, the active case, the claim's own guards) — never one the solution merely asserted.
- WITNESSES FOR FACT-DEPENDENT REFUTATIONS (2026-12-01): a refutation that used facts — stated values, a constant
  remainder modulo the facts, the values the facts fix, the problem equation's solutions — becomes a note only with
  an exact witness (`_counterexample` with seeds, then `_verify_point`): a full point where ALL trusted facts and
  restrictions in scope hold (disconnected ones too), the premises it used, the claim's written domain and integer
  domains, and the two sides are finite reals that differ; exact algebraic points the facts fix (x = √2) count.
  Unread conditions on its letters block it — for a conditional refutation (one that used the solution's unproved
  statements) too, since 2026-12-01; only the unknowns of the very equation a "both readings" witness uses as a premise
  are exempt. None found: inconclusive (never "proved", never "inconsistent"); a withheld conditional contradiction is
  kept in the diagnostics only, labelled as not validated against the problem's conditions. Pure arithmetic and
  constant differences WITHOUT facts are unconditional and unchanged.
- QUALIFIER SCOPE: domain words next to a letter list, explicit memberships, and "(và) đều / cùng / cũng là … số
  nguyên/dương/…" for the letter lists of the same sentence group (carried across ":" and line breaks); any other
  domain or qualifier phrase has an unresolved scope and makes the group's letters opaque. In the solution, every
  inequality, membership and qualifier of a sentence restricts all its claims, trailing ones included.
- EQUATIONS of the problem in its unknowns ("Giải phương trình $x^2 - 5x + 6 = 0$") are never assumed; they serve
  only to check a non-identity under its other reading (below).
- PROBLEM TEXT (`_problem_role`): the last cue word before an equality governs it, and an unfinished sentence (ended
  by ":", ";" or a line break, not by "." "?" "!" or a new part "b)") carries its words to what follows. Only a
  hypothesis ("Cho … biết rằng: $a + b + c = 0$", no goal or equation words in the sentence) becomes a fact. A
  condition the question asks for ("Tìm $m$ để … thỏa mãn: $x_1^2 - x_2^2 = 4m + 4$") and a case ("khi $x = y$",
  "nếu …") are never assumed and never equations: their letters only count as constrained; so is a hypothesis inside
  one part ("b) Cho $m = 3$."), which must not reach the other parts. "P = 2" in a goal, a requested condition or a
  case is a value, not a definition.

How a link is decided (exact; nothing is sampled):
- numbers only → exact value of each side; a false one is CERTAIN.
- otherwise lhs − rhs is written as one fraction: numerator 0 → an identity (confirmed); a nonzero number → CERTAIN
  (the sides always differ by it). Else it is reduced modulo the
  facts about its variables (Gröbner basis): 0 → true given the facts; a nonzero constant → CERTAIN contradiction with
  the stated facts; when the facts leave finitely many values (from linear or quadratic eliminants), the link is
  evaluated at each → CERTAIN when false at every one. Contradictory facts decide nothing.
- a non-identity whose letters are the unknowns of a problem equation is also evaluated at every solution of that
  equation: false under both readings (as an identity and at the roots) → CERTAIN.
- √v of a bare variable is read as t with v = t², t > 0; any other radical, |…|, or a variable exponent is decided only
  after stated values make it numeric.

What is reported (everything else is recorded with the reason it is not):
- a CERTAIN refutation of an asserted link — except the value of a letter, a link that introduces a new letter or sits
  in a definition sentence, "=" used for "≡" in a solution with a modulus (the sides differ by a multiple of it), a
  proof by contradiction ("vô lý", "mâu thuẫn"), and any step whose own letter values contradict the stated facts (a
  trial point, "Kiểm tra: a = 0, b = 1, c = 5"). Links in conditions or equations under discussion are reported
  only when they are numbers only.
- a COUNTEREXAMPLE (2026-12-01; `_counterexample`): for an asserted TRANSFORMATION (a chain of three or more members,
  or a link with a defined name) that is not an identity, with no new letter, not the value of a letter, not in a
  definition sentence and not a function rewritten in another variable. Only when NO letter involved (with every
  premise and restriction connected to it) is opaque. Bounded and deterministic: the free letters run over a small
  rational grid (squares under a square root, integers where stated), each premise is solved for one letter through
  its exact rational roots; at most MAX_WITNESS_POINTS grid points and MAX_WITNESS_WORK verified candidates. A
  candidate is accepted only after `_verify_point` re-checks EXACTLY every premise equation, every restriction and
  domain, the active case, every denominator and radicand of the claim and the premises, and that the sides differ.
  With stated conditions it is a certain refutation of THIS transformation under them (it also satisfies every earlier
  assertion about these letters); without any it is the "not an identity" finding. It never says the final answer is
  wrong. No point found, a bound reached or incomplete coverage: inconclusive, never confirmed, nothing reported.

CHAIN CONTEXT (2026-12-01; explanatory only, it never changes which links are reported). A frozen OFF/ON comparison
saw the examiner turn a refuted INTERMEDIATE link of "2022+b^2 = ab+bc+ca+b^2 = b(a+b)+c(b+c) = (a+b)(b+c)" into "the
conclusion 2022+b^2 = (a+b)(b+c) is false" (it is true under ab+bc+ca = 2022). Every link now records its chain
(`LinkCheck.chain`: an id from part, step and chain number, the written members in order, the link's position, the
first and last members). For a chain of three or more members with a reportable link, first = last is assessed
SEPARATELY (`_Reader.assess_endpoints`) with the existing decider and witness search and only the facts stated BEFORE
the chain (never its own links): "equal" only from an exact proof (identity, same number, zero remainder modulo
TRUSTED conditions), "conditional" when the proof uses the solution's unverified statements, "unequal" only with a
certificate as strong as a reported link's (different numbers, a constant difference, a verified exact witness — at
that point only), otherwise "unknown". Assessments run after every link was read (`_events`), at most
MAX_ENDPOINT_CHAINS within ENDPOINT_BUDGET_SECONDS; in the bounded child they follow the "final" item, so a deadline
there leaves every link intact and the endpoints "not_checked". The note for such a link says which link of which
chain it concerns, that its values apply to those two expressions only, that it alone shows neither different
endpoints nor anything about the answer, and gives the endpoint assessment once per chain.

Output: NOTES for the examiner through the same channel as modular_claims (never defects; acceptance is unchanged).
Bounded: per-member size, symbolic powers, number of terms, facts and points are capped; in the app the analysis runs
in a killable child process under a wall-clock deadline (`analyse_bounded`); checks completed before a timeout are
kept, the rest is reported as not checked.
"""

from __future__ import annotations

import re
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from itertools import pairwise, product
from typing import Any

import sympy as sp

from ..solvers.schemas import ModelSolution
from ..tools.expr import ExpressionError, parse

MAX_LINKS = 150  # per solution; the rest are counted as "link limit"
MAX_NOTES = 4
MAX_MEMBER_CHARS = 300
MAX_SYMBOLIC_POWER = 12  # x^k with k above this is not expanded
MAX_TERMS = 400  # terms of the expanded numerator
MAX_FACTS = 8  # facts sharing variables with one link
MAX_FACT_VARIABLES = 6
MAX_FACT_DEGREE = 4
MAX_POINTS = 8  # finite solution sets evaluated
MAX_BEZOUT = 16  # product of the facts' degrees (a bound on the number of points): over it, no Gröbner basis
MAX_ELIMINANT_DEGREE = 2  # finite values are computed exactly only from linear or quadratic eliminants
MAX_NUMBER_DIGITS = 300
WITNESS_TRIES = 40
_ZERO = sp.Rational(1, 10**30)


class Unreadable(ValueError):
    """Text this module does not read faithfully. Never guessed or repaired."""


# --- reading one member: LaTeX → tokens → app/tools/expr.py ----------------------------------------------------------

@dataclass(frozen=True)
class _Tok:
    kind: str  # num | name | const | func | op | open | close | comma
    text: str


_OPEN, _CLOSE = _Tok("open", "("), _Tok("close", ")")
# Words written in maths mode that would otherwise read as products of letters (max → m·a·x).
_WORDS = re.compile(r"(gcd|lcm|max|min|mod|sin|cos|tan|cot|log|ln|lim|deg|exp|det|sgn|and|or|if)(?![a-z])", re.I)
_GREEK = {"alpha", "beta", "gamma", "delta", "Delta", "lambda", "mu", "varphi", "phi", "theta", "omega", "epsilon",
          "varepsilon", "sigma", "tau", "rho"}
_SPACING = re.compile(r"\\(?:left|right|bigl|bigr|Bigl|Bigr|big|Big|bigg|Bigg)(?![A-Za-z])\s*\.?"
                      r"|\\displaystyle|\\[,;:! ]|\\q?quad(?![A-Za-z])|~")


def _ident(name: str) -> str:
    """A parser-safe identifier for a written name (never collides with expr.py constants such as E or pi)."""
    return "V" + name


def _display(ident: str) -> str:
    name = ident[1:]
    if name.endswith("p") and name[:-1] in _GREEK:
        return f"\\{name[:-1]}'"
    if name in _GREEK:
        return f"\\{name}"
    if "_" in name:
        letter, sub = name.split("_", 1)
        return f"{letter}_{{{sub}}}" if len(sub) > 1 else f"{letter}_{sub}"
    return name


def _clean(tex: str) -> str:
    text = tex.replace("−", "-").replace("·", "\\cdot ").replace("×", "\\times ")
    return _SPACING.sub(" ", text).strip().rstrip(".,;:").strip()


class _Lexer:
    def __init__(self, tex: str, functions: dict[str, tuple[str, list[_Tok], str]]) -> None:
        self.s, self.i, self.functions = tex, 0, functions
        self.applied: list[str] = []

    def read(self) -> list[_Tok]:
        tokens = self._sequence(None)
        if not tokens:
            raise Unreadable("empty")
        return tokens

    def _peek(self) -> str:
        return self.s[self.i] if self.i < len(self.s) else ""

    def _expect(self, char: str) -> None:
        if self._peek() != char:
            raise Unreadable("unbalanced")
        self.i += 1

    def _sequence(self, end: str | None) -> list[_Tok]:
        out: list[_Tok] = []
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == end:
                return out
            if c.isspace():
                self.i += 1
            elif c.isdigit():
                out.append(self._number())
            elif c.isascii() and c.isalpha():
                out.extend(self._letter())
            elif c == "\\":
                out.extend(self._command())
            elif c == "{":
                out.extend(self._group())
            elif c in "([":
                close = ")" if c == "(" else "]"
                self.i += 1
                inner = self._sequence(close)
                self._expect(close)
                if not inner:
                    raise Unreadable("empty parentheses")
                out += [_OPEN, *inner, _CLOSE]
            elif c in "+-*/":
                self.i += 1
                out.append(_Tok("op", c))
            elif c == "^":
                self.i += 1
                out += [_Tok("op", "^"), *self._argument()]
            else:
                raise Unreadable(f"symbol {c}")
        if end is not None:
            raise Unreadable("unbalanced")
        return out

    def _number(self) -> _Tok:
        j = self.i
        while j < len(self.s) and self.s[j].isdigit():
            j += 1
        if j + 1 < len(self.s) and self.s[j] in ".," and self.s[j + 1].isdigit():
            raise Unreadable("decimal or grouped number")
        token = _Tok("num", self.s[self.i:j])
        self.i = j
        return token

    def _letter(self) -> list[_Tok]:
        word = re.match(r"[A-Za-z]+", self.s[self.i:])
        if word and _WORDS.match(word.group(0)):
            raise Unreadable(f"word {word.group(0)[:8]}")
        letter = self.s[self.i]
        self.i += 1
        sub = ""
        if self._peek() == "_":
            self.i += 1
            if self._peek() == "{":
                end = self.s.find("}", self.i)
                if end < 0:
                    raise Unreadable("unbalanced")
                sub, self.i = self.s[self.i + 1:end].strip(), end + 1
            else:
                sub = self._peek()
                self.i += 1
            if not re.fullmatch(r"[A-Za-z0-9]{1,3}", sub):
                raise Unreadable("subscript")
        if self._peek() == "'":
            raise Unreadable("prime")
        if letter.isupper() and not sub and re.match(r"\s*[A-Z]", self.s[self.i:]):
            raise Unreadable("two capitals (geometry)")
        rest = self.s[self.i:].lstrip()
        if rest.startswith("(") and not sub:
            if letter in self.functions:
                self.i = len(self.s) - len(rest) + 1
                argument = self._sequence(")")
                self._expect(")")
                if not argument:
                    raise Unreadable("empty argument")
                variable, body, _ = self.functions[letter]
                self.applied.append(letter)
                out = [_OPEN]
                for token in body:
                    out += [_OPEN, *argument, _CLOSE] if token == _Tok("name", _ident(variable)) else [token]
                return [*out, _CLOSE]
            if letter.isupper() or letter in "fgh":
                raise Unreadable("function not defined in the text")
        return [_Tok("name", _ident(f"{letter}_{sub}" if sub else letter))]

    def _command(self) -> list[_Tok]:
        match = re.match(r"\\([A-Za-z]+)", self.s[self.i:])
        if not match:
            raise Unreadable("escaped symbol")
        name = match.group(1)
        self.i += match.end()
        if name in ("frac", "dfrac", "tfrac"):
            top, bottom = self._argument(), self._argument()
            return [_OPEN, *top, _Tok("op", "/"), *bottom, _CLOSE]
        if name == "sqrt":
            index = None
            if self._peek() == "[":
                self.i += 1
                index = self._sequence("]")
                self._expect("]")
            radicand = self._argument()
            if index is None:
                return [_Tok("func", "sqrt"), _OPEN, *radicand, _CLOSE]
            return [_Tok("func", "root"), _OPEN, *radicand, _Tok("comma", ","), *index, _CLOSE]
        if name in ("cdot", "times"):
            return [_Tok("op", "*")]
        if name == "div":
            return [_Tok("op", "/")]
        if name == "pi":
            return [_Tok("const", "pi")]
        if name in _GREEK:
            if self._peek() == "'":
                self.i += 1
                name += "p"
            return [_Tok("name", _ident(name))]
        raise Unreadable(f"\\{name}")

    def _argument(self) -> list[_Tok]:
        while self._peek().isspace():
            self.i += 1
        c = self._peek()
        if c == "{":
            return self._group()
        self.i += 1
        if c.isdigit():
            return [_Tok("num", c)]
        if c.isascii() and c.isalpha():
            return [_Tok("name", _ident(c))]
        if c == "\\":
            self.i -= 1
            return [_OPEN, *self._command(), _CLOSE]
        raise Unreadable("argument")

    def _group(self) -> list[_Tok]:
        self._expect("{")
        inner = self._sequence("}")
        self._expect("}")
        if not inner:
            raise Unreadable("empty group")
        return [_OPEN, *inner, _CLOSE]


def _ascii(tokens: list[_Tok]) -> str:
    out: list[str] = []
    previous: _Tok | None = None
    for token in tokens:
        if previous is not None and previous.kind in ("num", "name", "const", "close") and \
                token.kind in ("num", "name", "const", "open", "func"):
            if previous.kind == "num" and token.kind == "num":
                raise Unreadable("adjacent numbers")
            out.append("*")
        out.append(token.text)
        previous = token
    return "".join(out)


def _lexer(tex: str, functions: dict[str, tuple[str, list[_Tok], str]]) -> _Lexer:
    text = _clean(tex)
    if not text or len(text) > MAX_MEMBER_CHARS:
        raise Unreadable("empty or too long")
    return _Lexer(text, functions)


def _expression(tokens: list[_Tok], guards: list[tuple[str, Any]] | None = None) -> Any:
    names = {t.text for t in tokens if t.kind == "name"}
    try:
        value = parse(_ascii(tokens), allowed_symbols=names, guards=guards)
    except ExpressionError as exc:
        raise Unreadable(str(exc)) from exc
    if not isinstance(value, sp.Expr) or isinstance(value, sp.Tuple) or value.has(sp.zoo, sp.nan, sp.oo, -sp.oo):
        raise Unreadable("not a single finite expression")
    return value


# --- splitting a math segment into chains -----------------------------------------------------------------------------

_REL = re.compile(r"\\not\s*(?:=|\\equiv)"
                  r"|\\(?:Longleftrightarrow|Leftrightarrow|Longrightarrow|Rightarrow|Leftarrow|implies|iff|"
                  r"leftrightarrow|rightarrow|to|leqslant|geqslant|leq|geq|le|ge|neq|ne|lt|gt|approx|simeq|sim|"
                  r"equiv|mid|nmid|vdots|in|notin|ni|subset|subseteq|supset|perp|parallel|cong|propto)(?![A-Za-z])"
                  r"|:=|=|<|>|≤|≥|≠|⇒|⇔|→|⋮|≡|∈|∉")
# A comma between digits ("2,25", Vietnamese decimal) is not a separator: the member is then unreadable.
_SEPARATOR = re.compile(r"(?<!\d),|,(?!\d)|;|\\(?:text|mbox|textrm|mathrm|hspace)\s*\{[^{}]*\}|\\q?quad(?![A-Za-z])")
_ROW_SKIP = re.compile(r"\\(?:equiv|mid|nmid|vdots|in|notin|ni|subset|subseteq|supset|pmod|bmod|mod)(?![A-Za-z])"
                       r"|[≡⋮∈∉]")
_ENV = re.compile(r"\\begin\s*\{[a-z*]+\}(?:\s*\{[^{}]*\})?|\\end\s*\{[a-z*]+\}")
_IMPLIES = re.compile(r"\\(?:Rightarrow|Longrightarrow|implies)|⇒")
_EQUIVALENT = re.compile(r"\\(?:Leftrightarrow|Longleftrightarrow|iff)|⇔")


@dataclass
class _Chain:
    members: list[str]
    alternatives: bool  # rows of "\left[ …" (one of them holds, not all)
    premise: bool  # before a "⇒" in its row: a case or hypothesis, not a claim
    consequence: bool  # after a "⇒" in its row: claimed, whatever the sentence's words
    equivalence: bool  # the row has "⇔": equations being solved, nothing asserted


def _pieces(row: str) -> list[tuple[str, str]]:
    """("m", member) / ("rel", relation) / ("sep", "") at brace and parenthesis depth 0."""
    out: list[tuple[str, str]] = []
    depth, start, i = 0, 0, 0
    while i < len(row):
        c = row[i]
        if depth == 0:
            match = _REL.match(row, i) or _SEPARATOR.match(row, i)
            if match:
                out.append(("m", row[start:i]))
                text = match.group(0)
                out.append(("sep", "") if _SEPARATOR.fullmatch(text) else ("rel", text))
                i = start = match.end()
                continue
        if c in "{([":
            depth += 1
        elif c in "})]":
            depth = max(0, depth - 1)
        i += 1
    out.append(("m", row[start:]))
    return out


def _chains(segment: str) -> tuple[list[_Chain], int]:
    """Equality chains of a segment, and the number of rows skipped (congruences, divisibility, sets)."""
    alternatives = bool(re.search(r"\\left\s*\[", segment))
    text = re.sub(r"\\left\s*\[|\\left\s*\\\{|\\right\s*\.", " ", segment)
    text = _ENV.sub(" ", text).replace("&", " ")
    chains: list[_Chain] = []
    skipped = 0
    for row in re.split(r"\\\\", text):
        if not row.strip():
            continue
        if _ROW_SKIP.search(row):
            skipped += 1
            continue
        equivalence = bool(_EQUIVALENT.search(row))
        current: list[str] = []
        row_chains: list[tuple[list[str], bool]] = []  # (members, before the row's first "⇒")
        implied = False
        for kind, value in _pieces(row):
            if kind == "m":
                current.append(value)
            elif kind == "rel" and value in ("=", ":="):
                continue
            else:
                row_chains.append((current, not implied))
                implied = implied or bool(_IMPLIES.fullmatch(value))
                current = []
        row_chains.append((current, False))
        has_implication = bool(_IMPLIES.search(row))
        for k, (members, before_arrow) in enumerate(row_chains):
            # An aligned row "&= …" continues the previous row's chain.
            if k == 0 and len(members) >= 2 and not members[0].strip() and chains and chains[-1].members:
                chains[-1].members.extend(members[1:])
                continue
            if len(members) >= 2:
                chains.append(_Chain(members, alternatives, has_implication and before_arrow,
                                     has_implication and not before_arrow, equivalence))
    return chains, skipped


_INEQUALITY = {"<": "<", ">": ">", "≤": "<=", "≥": ">=", "≠": "!=", "\\lt": "<", "\\gt": ">", "\\le": "<=",
               "\\leq": "<=", "\\leqslant": "<=", "\\ge": ">=", "\\geq": ">=", "\\geqslant": ">=", "\\ne": "!=",
               "\\neq": "!="}
_MEMBERSHIP = re.compile(r"\s*((?:[A-Za-z](?:_(?:\{\s*[A-Za-z0-9]{1,3}\s*\}|[A-Za-z0-9]))?\s*,\s*)*"
                         r"[A-Za-z](?:_(?:\{\s*[A-Za-z0-9]{1,3}\s*\}|[A-Za-z0-9]))?)\s*(?:\\in|∈)\s*"
                         r"\\mathbb\s*\{?\s*([RQZN])\s*\}?\s*(\^\s*\{?\s*[*+]\s*\}?|_\s*\{?\s*\+\s*\}?)?\s*")


@dataclass
class _RowReading:
    """What the inequality and membership rows of a segment state: (left, rel, right) triples in LaTeX, letters with
    an integer domain, and the letters of every row that could not be read completely."""

    triples: list[tuple[str, str, str]] = field(default_factory=list)
    integers: set[str] = field(default_factory=set)
    unread: set[str] = field(default_factory=set)


def _inequality_rows(segment: str) -> _RowReading:
    out = _RowReading()
    alternatives = bool(re.search(r"\\left\s*\[", segment))
    text = re.sub(r"\\left\s*\[|\\left\s*\\\{|\\right\s*\.", " ", segment)
    text = _ENV.sub(" ", text).replace("&", " ")
    for row in re.split(r"\\\\", text):
        member = _MEMBERSHIP.fullmatch(row)
        if member:
            letters, field_, mark = member.groups()
            names = [s.strip() for s in letters.split(",")]
            if field_ in "ZN":
                out.integers.update(_raw_idents(" ".join(names)))
            if field_ == "N" or mark:  # ℕ: ≥ 0; ℕ*, ℤ⁺, ℝ⁺…: > 0
                rel = ">" if mark else ">="
                out.triples.extend((n, rel, "0") for n in names)
            continue
        if _ROW_SKIP.search(row):
            out.unread |= _raw_idents(row)  # congruences, divisibility, other sets
            continue
        pieces = _pieces(row)
        relations = [v for k, v in pieces if k == "rel"]
        if not any(r in _INEQUALITY for r in relations):
            continue
        if alternatives or any(r not in _INEQUALITY and r != "=" for r in relations):
            out.unread |= _raw_idents(row)
            continue
        groups: list[list[tuple[str, str]]] = [[]]
        for kind, value in pieces:
            if kind == "sep":
                groups.append([])
            else:
                groups[-1].append((kind, value))
        pending: list[str] = []  # "a, b, c > 0": bare letters waiting for the relation of the group that has one
        for group in groups:
            members = [v for k, v in group if k == "m"]
            rels = [v for k, v in group if k == "rel"]
            if not rels:
                if len(members) == 1 and _BARE_LETTER.fullmatch(members[0]):
                    pending.append(members[0])
                elif any(m.strip() for m in members):
                    out.unread |= _raw_idents(row)
                continue
            for left, rel, right in zip(members, rels, members[1:], strict=False):
                if rel in _INEQUALITY:
                    out.triples.append((left, _INEQUALITY[rel], right))
            if pending:
                if _BARE_LETTER.fullmatch(members[0]) and rels[0] in _INEQUALITY:
                    out.triples.extend((p, _INEQUALITY[rels[0]], members[1]) for p in pending)
                else:
                    out.unread |= _raw_idents(" ".join(pending))
                pending = []
        if pending:
            out.unread |= _raw_idents(" ".join(pending))
    return out


# A subscript is one character, or up to three in braces: "x_1x_2" is x_1 · x_2.
_RAW_NAME = re.compile(r"\\([A-Za-z]+)'?|([A-Za-z])(?:_(?:\{\s*([A-Za-z0-9]{1,3})\s*\}|([A-Za-z0-9])))?")


def _raw_idents(tex: str) -> set[str]:
    """Every letter name written in a piece of LaTeX (commands other than Greek letters ignored)."""
    found: set[str] = set()
    for match in _RAW_NAME.finditer(tex):
        command, letter, braced, single = match.groups()
        sub = braced or single
        if command is not None:
            if command in _GREEK:
                found.add(_ident(command + ("p" if match.group(0).endswith("'") else "")))
        elif letter is not None:
            found.add(_ident(f"{letter}_{sub}" if sub else letter))
    return found


# --- sentences --------------------------------------------------------------------------------------------------------

_MATH = re.compile(r"\$\$(.+?)\$\$|\$(.+?)\$|\\\((.+?)\\\)|\\\[(.+?)\\\]", re.S)


@dataclass
class _Sentence:
    text: str  # words, math replaced by ⟨k⟩
    math: list[str]


def _sentences(text: str) -> list[_Sentence]:
    pieces: list[_Sentence] = [_Sentence("", [])]
    last = 0
    for match in _MATH.finditer(text):
        _add_words(pieces, text[last:match.start()])
        pieces[-1].text += f"⟨{len(pieces[-1].math)}⟩"
        pieces[-1].math.append(next(g for g in match.groups() if g is not None))
        last = match.end()
    _add_words(pieces, text[last:])
    return [p for p in pieces if p.math or p.text.strip()]


def _add_words(pieces: list[_Sentence], words: str) -> None:
    parts = re.split(r"(?<=[.;:])\s+|(?<=[.;:])$|\n+", words)
    pieces[-1].text += parts[0]
    for part in parts[1:]:
        pieces.append(_Sentence(part, []))


def _words(pattern: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{pattern})(?!\w)", re.IGNORECASE)


# A case condition starts here; the segments after it are conditions until a consequence word.
_CASE = _words(r"giả sử|nếu|với(?!\s+mọi)|khi(?!\s+đó)(?!\s+và\s+chỉ)|xét|trường hợp|thay|tại|ngược lại|th\s*\d|"
               r"thử|chọn|lấy|cho(?!\s+nên)")
_CONSEQUENCE = _words(r"thì|ta có|ta được|ta thu được|được|suy ra|nên|do đó|khi đó|vậy|lúc đó|có")
# A case LABEL alone ("TH1:", "Trường hợp 2:", "Xét các trường hợp:"): the next sentence opens with its condition.
_CASE_LABEL = _words(r"th\s*\d+|trường hợp|xét")
_PENDING_CASE = _words(r"th\s*\d+|trường hợp|xét|thử|chọn|lấy|giả sử|nếu|kiểm tra")
_DEFINING = _words(r"đặt|gọi|kí hiệu|ký hiệu")
# Not asserted: equations or roots under discussion, conditions, extremum and equality cases, alternatives.
_CONDITION = _words(r"phương trình|nghiệm|để|sao cho|chỉ khi|thỏa mãn|thoả mãn|tồn tại|dấu bằng|dấu|đẳng thức xảy ra|"
                    r"xảy ra|nhỏ nhất|lớn nhất|min|max|hoặc|cần|tìm|giải|hàm số|đồ thị|đường thẳng|parabol")
_GOAL = _words(r"chứng minh|chứng tỏ|cần chứng minh|ta cần|phải chứng minh")
_RETRACT = re.compile(r"\?|" + _words(r"sai|không đúng|không bằng|không thể|loại|xấp xỉ|khoảng").pattern, re.IGNORECASE)
_CONTRADICTION = _words(r"vô lý|vô lí|mâu thuẫn|trái giả thiết")
_DISJUNCTION = _words(r"hoặc")
# Problem text: a goal sentence's equalities are not hypotheses; roots, equations and graphs constrain their letters.
_PROBLEM_GOAL = _words(r"chứng minh|chứng tỏ|tính|tìm|giải|rút gọn|so sánh|xác định|hỏi")
_PROBLEM_ROOTS = _words(r"nghiệm|phương trình|hệ|hàm số|đồ thị|đường thẳng|parabol")
# Domain words of the problem for the letters of a bare list next to them ("Cho $a,b,c$ là các số thực dương",
# "Cho các số nguyên dương $x, y$"). A qualifier this module does not represent makes the letters opaque.
_DOMAIN_WORDS = [
    (_words(r"số nguyên dương|nguyên dương|số tự nhiên khác 0"), {"integer", "positive"}),
    (_words(r"số tự nhiên"), {"integer", "nonnegative"}),
    (_words(r"số nguyên(?!\s+tố)"), {"integer"}),
    (_words(r"nguyên(?!\s+tố)"), {"integer"}),  # "giá trị nguyên", "$x$ nguyên"
    (_words(r"không âm"), {"nonnegative"}),
    (_words(r"(?<!không\s)âm"), {"negative"}),
    (_words(r"dương"), {"positive"}),
    (_words(r"khác 0|khác không"), {"nonzero"}),
]
_UNREAD_QUALIFIER = _words(r"nguyên tố|chẵn|lẻ|chính phương|phân biệt|chữ số|khác nhau|tối giản|bội|ước|lớn hơn|"
                           r"nhỏ hơn|không vượt quá|không nhỏ hơn|không lớn hơn|thuộc|trong khoảng|đoạn")


def _domain_flags(words: str) -> tuple[set[str], bool]:
    """The domain flags stated in these words, and whether some qualifier was not understood."""
    flags: set[str] = set()
    unread = bool(_UNREAD_QUALIFIER.search(words))  # before anything is consumed: "số nguyên tố" is not "số nguyên"
    for pattern, stated in _DOMAIN_WORDS:
        if pattern.search(words):
            flags |= stated
            words = pattern.sub(" ", words)
    return flags, unread


_QUALIFIER = re.compile("|".join(p.pattern for p, _ in _DOMAIN_WORDS) + "|" + _UNREAD_QUALIFIER.pattern,
                        re.IGNORECASE)
_ALL_ARE = _words(r"(?:và\s+)?(?:đều|cùng|cũng)(?:\s+là)?")


def _bare_list(segment: str) -> bool:
    """"$a, b, c$": a comma list of bare letters."""
    names = [s.strip() for s in re.split(r",|;", segment)]
    return any(names) and all(_BARE_LETTER.fullmatch(n) for n in names if n)


# The LAST of these cue words before an equality of the problem governs it, also across a ":", ";" or line break
# that does not end the sentence ("Tìm $m$ để … thỏa mãn: $x_1^2 - x_2^2 = 4m + 4$" asks for that condition).
_PROBLEM_CUES = {
    "request": _words(r"để|sao cho|thỏa mãn|thoả mãn|biết rằng|biết|với điều kiện"),
    "case": _words(r"khi(?!\s+đó)|nếu|với(?!\s+mọi)|trường hợp"),
    "hypothesis": _words(r"(?<!chia\s)cho(?!\s+nên)|giả sử|giả thiết"),
    "consequence": _words(r"thì"),
    "defining": _DEFINING,
    "goal": _PROBLEM_GOAL,
    "roots": _PROBLEM_ROOTS,
}
# A sub-part ("b)", "2)", "ý a") starts a new context; so does a problem number ("Câu 2.", which is not a part).
_PROBLEM_PART = re.compile(r"\s*(?:[a-h]\s*\)|[a-h]\.\s|\d{1,2}\s*\)|ý\s+[0-9a-h]\b)", re.IGNORECASE)
_PROBLEM_NUMBER = re.compile(r"\s*(?:câu|bài|phần)\s+\d{1,2}\b", re.IGNORECASE)
# "P = 2" is a value, not a definition: in a goal, a requested condition or a case it is never taken as one.
_BARE_VALUE = re.compile(r"\s*[-+]?\s*(?:\d+|\\[dt]?frac\s*\{\s*\d+\s*\}\s*\{\s*\d+\s*\})\s*")


def _problem_role(context: str, whole: str) -> str:
    """How the problem text supplies an equality. `context`: the words before it in its sentence, after what an
    unfinished sentence (ended by ":", ";" or a line break) carries; `whole`: the whole sentence with that carry.
    hypothesis (a fact) · equation (the problem's equation: never assumed) · requested (a condition the question asks
    for) · case (holds only in that case) · definition · goal (to be shown). Only "hypothesis" becomes a fact;
    requested and case conditions only constrain their letters (nothing is assumed from them)."""
    last, cue = -1, None
    for name, pattern in _PROBLEM_CUES.items():
        for match in pattern.finditer(context):
            if match.end() > last:
                last, cue = match.end(), name
    if cue == "case":
        return "case"
    if cue == "request" and _PROBLEM_GOAL.search(context):
        return "requested"
    if cue == "defining":
        return "definition"
    if _PROBLEM_ROOTS.search(whole):
        return "equation"
    if _PROBLEM_GOAL.search(whole):
        return "goal"
    return "hypothesis"


# --- facts and decisions ----------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Fact:
    poly: Any  # expanded numerator of lhs − rhs (a polynomial in its symbols)
    shown: str  # "$x_1 + x_2 = \frac{7}{2}$ (bước 2)"
    linear: bool
    # Provenance: "hypothesis" (the problem's), "case" (a case condition, inside its step), "substitution" ("Đặt …"),
    # "assertion" (an equality the solution asserted and this module could NOT verify), "equation" (the problem's
    # equation in its unknowns: never assumed). Anything decided with an "assertion" is only conditional.
    source: str = "hypothesis"
    lhs: Any = None  # the sides as read (definitions substituted): a candidate point is checked against these exactly
    rhs: Any = None


@dataclass(frozen=True)
class _Restriction:
    """A stated inequality or domain: `expr rel 0` with rel in {">", ">=", "!="}."""

    expr: Any
    rel: str
    shown: str
    source: str  # hypothesis | case | assertion | domain


# Restriction sources allowed to EXCLUDE points from a certificate (a counterexample may use every restriction: more
# restrictions only shrink its search).
TRUSTED_SOURCES = frozenset({"hypothesis", "domain", "case", "claim", "substitution"})
PREMISE_TRUST = {"hypothesis": "giả thiết của đề", "case": "điều kiện của trường hợp đang xét",
                 "substitution": "phép đặt của lời giải", "equation": "phương trình của đề (không được giả định)",
                 "assertion": "đẳng thức lời giải tự khẳng định, CHƯA được kiểm tra"}


@dataclass
class _Definition:
    value: Any
    shown: str  # "$A = x_1(3x_2 + x_1) + x_2^2$ (đề bài)"
    # the domain guards of the WRITTEN body ("Q = (x-1)/(√x - 1)": x - 1 ≠ 0, √x - 1 ≠ 0, x ≥ 0): every use of the
    # name carries them, whatever the substituted value simplifies to
    guards: tuple[tuple[str, Any], ...] = ()


@dataclass
class _Scope:
    names: dict[str, _Definition] = field(default_factory=dict)
    functions: dict[str, tuple[str, list[_Tok], str]] = field(default_factory=dict)
    facts: list[_Fact] = field(default_factory=list)
    constrained: set[str] = field(default_factory=set)
    seen: set[str] = field(default_factory=set)  # every letter written so far (problem and earlier text)
    equations: tuple[_Fact, ...] = ()  # the problem's equations in its unknowns (never assumed as facts)
    # Letters touched by something this module could not represent exactly (an unreadable member or restriction, a
    # set row, a root of an equation, a requested condition, an equation under discussion, alternatives): no
    # counterexample is ever claimed for them. ("constrained" also covers represented non-linear facts.)
    opaque: set[str] = field(default_factory=set)
    restrictions: list[_Restriction] = field(default_factory=list)
    integers: set[str] = field(default_factory=set)  # letters stated to be integers (problem or solution)
    trusted_integers: set[str] = field(default_factory=set)  # … by the problem only
    # Letters of a sentence about an equation or its roots: opaque like the rest, EXCEPT for a witness whose premises
    # include that very equation (the "both readings" check), where the equation is represented exactly.
    root_opaque: set[str] = field(default_factory=set)

    def copy(self) -> _Scope:
        return _Scope(dict(self.names), dict(self.functions), list(self.facts), set(self.constrained),
                      set(self.seen), self.equations, set(self.opaque), list(self.restrictions),
                      set(self.integers), set(self.trusted_integers), set(self.root_opaque))


@dataclass
class _Decision:
    outcome: str  # confirmed | refuted | not_identity | inconclusive
    certified: bool = False
    detail: str = ""
    difference: Any = None
    left_value: Any = None
    right_value: Any = None
    witness: dict[Any, Any] = field(default_factory=dict)
    at_witness: tuple[Any, Any] | None = None  # (left, right) at the witness point
    facts: list[_Fact] = field(default_factory=list)
    linear_facts_only: bool = True
    # exact points the decision itself found (stated values, or the values the facts fix), back in the claim's
    # letters: the first candidates for the witness a fact-dependent refutation needs before it can be reported
    seeds: list[dict[Any, Any]] = field(default_factory=list)


def _latex(value: Any, names: dict[Any, str]) -> str:
    return str(sp.latex(value, symbol_names=names))


def _numeric_zero(value: Any) -> bool | None:
    """True / False when certain, None when not (also when the number is too large to evaluate quickly)."""
    if value.is_Rational:
        return bool(value == 0)
    if sp.count_ops(value) > 200 or any(len(str(abs(n.p))) > MAX_NUMBER_DIGITS or len(str(n.q)) > MAX_NUMBER_DIGITS
                                        for n in value.atoms(sp.Rational)):
        return None
    try:
        approx = sp.N(value, 50)
        real, imag = approx.as_real_imag()
        if abs(real) > _ZERO or abs(imag) > _ZERO:
            return False
    except (TypeError, ValueError, ArithmeticError):
        return None
    return True if bool(sp.simplify(value) == 0) else None


def _fact_poly(lhs: Any, rhs: Any) -> Any | None:
    """The polynomial form of lhs = rhs, or None when it is not a polynomial equation (radicals, exponents)."""
    numerator, denominator = sp.fraction(sp.together(lhs - rhs))
    symbols = sorted(numerator.free_symbols | denominator.free_symbols, key=str)
    if not symbols or not numerator.is_polynomial(*symbols) or not denominator.is_polynomial(*symbols):
        return None
    poly = sp.expand(numerator)
    symbols = sorted(poly.free_symbols, key=str)
    if not symbols:
        return None
    form = sp.Poly(poly, *symbols)
    # Rational coefficients only (a fact with √2 in it is not used), and a bounded degree.
    if form.total_degree() > MAX_FACT_DEGREE or not all(c.is_Rational for c in form.coeffs()):
        return None
    return poly


def _too_big(value: Any) -> bool:
    for power in value.atoms(sp.Pow):
        if not power.base.free_symbols:
            continue
        square_root = power.base.is_Symbol and power.exp.is_Rational and power.exp.q == 2  # √v: read as t, v = t²
        if not (power.exp.is_Integer or square_root) or abs(power.exp) > MAX_SYMBOLIC_POWER:
            return True
    return bool(sp.count_ops(value) > 400)


class _Decider:
    def __init__(self) -> None:
        self._bases: dict[tuple[Any, ...], Any] = {}
        self._points: dict[tuple[Any, ...], list[dict[Any, Any]] | None] = {}
        # Set by the reader before each decision: the stated restrictions and domain guards, and the integer letters.
        # A point fixed by the facts counts only where all of them hold exactly.
        self.domain: tuple[list[Any], frozenset[str]] = ([], frozenset())
        self._swap: dict[Any, Any] = {}

    def decide(self, lhs: Any, rhs: Any, facts: list[_Fact], equations: tuple[_Fact, ...] = ()) -> _Decision:
        """`equations`: the problem's equations in its unknowns ("Giải phương trình …"); never assumed, used only to
        check a non-identity under its other reading (at the equation's solutions)."""
        if _too_big(lhs) or _too_big(rhs):
            return _Decision("inconclusive", detail="too large")
        # Stated values x = c are substituted first: radicals of stated numbers become numbers.
        values = self._values(facts)
        lhs_v, rhs_v = lhs.xreplace(values), rhs.xreplace(values)
        if not (lhs_v - rhs_v).free_symbols:
            used = [f for f in facts if f.poly.free_symbols & (lhs.free_symbols | rhs.free_symbols)]
            zero = _numeric_zero(sp.nsimplify(lhs_v - rhs_v) if lhs_v.has(sp.Float) else lhs_v - rhs_v)
            if zero is None:
                return _Decision("inconclusive", detail="numeric value not decided")
            return _Decision("confirmed" if zero else "refuted", certified=not zero, left_value=lhs_v,
                             right_value=rhs_v, facts=used, detail="numbers" if not used else "stated values",
                             seeds=[values] if used else [])
        # √v of a bare variable: v = t², t > 0.
        radicals = {p.base for p in (lhs.atoms(sp.Pow) | rhs.atoms(sp.Pow))
                    if p.base.is_Symbol and p.exp.is_Rational and p.exp.q == 2}
        swap = {v: sp.Symbol(f"T{v.name}", positive=True) ** 2 for v in radicals}
        self._swap = swap
        lhs_t, rhs_t = lhs.xreplace(swap), rhs.xreplace(swap)
        numerator, denominator = sp.fraction(sp.together(lhs_t - rhs_t))
        symbols = sorted(numerator.free_symbols | denominator.free_symbols, key=str)
        if not numerator.is_polynomial(*symbols) or not denominator.is_polynomial(*symbols):
            return _Decision("inconclusive", detail="not a rational expression")
        numerator = sp.expand(numerator)
        if numerator == 0:
            return _Decision("confirmed", detail="identity")
        form = sp.Poly(numerator, *symbols)
        if len(form.terms()) > MAX_TERMS:
            return _Decision("inconclusive", detail="too large")
        rational = all(c.is_Rational for c in form.coeffs())
        difference = sp.factor(numerator / denominator)
        if difference.is_number:  # "(x+1)^2 = x^2 + 2x + 2": the sides always differ by the same nonzero number
            return _Decision("refuted", certified=True, detail="constant difference", difference=difference)
        relevant = self._relevant(facts, set(numerator.free_symbols), swap)
        if relevant is None:
            return _Decision("inconclusive", detail="too many facts", difference=difference)
        polys = [p for p, _ in relevant]
        used = [f for _, f in relevant]
        if polys and not rational:  # √2 in the coefficients: not reduced modulo the facts
            return _Decision("inconclusive", detail="irrational coefficients", difference=difference, facts=used)
        bezout = 1
        for poly in polys:
            bezout *= max(1, sp.Poly(poly, *sorted(poly.free_symbols, key=str)).total_degree())
        if bezout > MAX_BEZOUT:
            return _Decision("inconclusive", detail="facts too large", difference=difference, facts=used)
        linear = all(f.linear for f in used) and not radicals & {s for f in used for s in f.poly.free_symbols}
        if not polys:
            return self._both_readings(lhs_t, rhs_t, numerator, denominator, difference, [], [], equations, swap) or \
                self._not_identity(lhs_t, rhs_t, difference, [], [], True, swap)
        gens = tuple(sorted(set().union(*(p.free_symbols for p in polys)) | set(numerator.free_symbols), key=str))
        basis = self._basis(tuple(polys), gens)
        if basis is None:
            return _Decision("inconclusive", detail="facts not reduced", difference=difference, facts=used)
        if list(basis.exprs) == [1]:
            return _Decision("inconclusive", detail="contradictory facts", facts=used)
        remainder = sp.expand(basis.reduce(numerator)[1])
        if remainder == 0:
            return _Decision("confirmed", detail="given the stated facts", facts=used)
        left, right = self._side(lhs_t, basis), self._side(rhs_t, basis)
        if remainder.is_number:
            fixed = self._solutions(basis, gens) if basis.is_zero_dimensional else None
            return _Decision("refuted", certified=True, detail="constant difference given the stated facts",
                             difference=difference, left_value=left, right_value=right, facts=used,
                             seeds=self._seeds(self._in_domain(fixed) if fixed else None))
        if basis.is_zero_dimensional and numerator.free_symbols <= set(gens):
            decision = self._at_points(basis, gens, numerator, denominator, lhs_t, rhs_t)
            if decision is not None:
                decision.facts, decision.difference = used, difference
                decision.left_value = decision.left_value if decision.left_value is not None else left
                decision.right_value = decision.right_value if decision.right_value is not None else right
                return decision
            return _Decision("inconclusive", detail="finite values not decided", difference=difference, facts=used)
        return self._both_readings(lhs_t, rhs_t, numerator, denominator, difference, polys, used, equations, swap) or \
            self._not_identity(lhs_t, rhs_t, difference, polys, used, linear, swap)

    def _both_readings(self, lhs: Any, rhs: Any, numerator: Any, denominator: Any, difference: Any, polys: list[Any],
                       used: list[_Fact], equations: tuple[_Fact, ...], swap: dict[Any, Any]) -> _Decision | None:
        """Not an identity. When its letters are the unknowns of an equation of the problem, the link may be meant only
        for the solutions: it is then evaluated at every solution (with the stated facts). False at all of them → false
        under either reading, so certain."""
        found = self._relevant(list(equations), set(numerator.free_symbols), swap)
        if not found:
            return None
        if not all(c.is_Rational for c in sp.Poly(numerator, *sorted(numerator.free_symbols, key=str)).coeffs()):
            return None
        combined = tuple(polys + [p for p, _ in found])
        bezout = 1
        for poly in combined:
            bezout *= max(1, sp.Poly(poly, *sorted(poly.free_symbols, key=str)).total_degree())
        if bezout > MAX_BEZOUT:
            return None
        gens = tuple(sorted(set().union(*(p.free_symbols for p in combined)) | set(numerator.free_symbols), key=str))
        basis = self._basis(combined, gens)
        if basis is None or list(basis.exprs) == [1] or not basis.is_zero_dimensional or \
                not numerator.free_symbols <= set(gens):
            return None
        decision = self._at_points(basis, gens, numerator, denominator, lhs, rhs)
        if decision is None:
            return None
        decision.detail = "not an identity, and false at every solution of the equation"
        decision.facts, decision.difference = used + [f for _, f in found], difference
        return decision

    @staticmethod
    def _values(facts: list[_Fact]) -> dict[Any, Any]:
        values: dict[Any, Any] = {}
        for fact in facts:
            symbols = fact.poly.free_symbols
            if len(symbols) == 1 and fact.linear:
                (symbol,) = symbols
                solution = sp.solve(fact.poly, symbol)
                if len(solution) == 1 and solution[0].is_Rational:
                    if symbol in values and values[symbol] != solution[0]:
                        return {}  # contradictory stated values: none is used
                    values[symbol] = solution[0]
        return values

    @staticmethod
    def _relevant(facts: list[_Fact], symbols: set[Any], swap: dict[Any, Any]) -> list[tuple[Any, _Fact]] | None:
        """Facts connected to the link's variables (through shared variables), with the √ substitution applied."""
        pool = [(f.poly.xreplace(swap), f) for f in facts]
        wanted, chosen = set(symbols), []
        changed = True
        while changed:
            changed = False
            for item in pool:
                if item not in chosen and item[0].free_symbols & wanted:
                    chosen.append(item)
                    wanted |= item[0].free_symbols
                    changed = True
        if len(chosen) > MAX_FACTS or len(wanted) > MAX_FACT_VARIABLES + len(symbols):
            return None
        return chosen

    def _basis(self, polys: tuple[Any, ...], gens: tuple[Any, ...]) -> Any:
        key = (polys, gens)
        if key not in self._bases:
            try:
                self._bases[key] = sp.groebner(list(polys), *gens, order="lex")
            except (sp.PolynomialError, ValueError, TypeError):
                self._bases[key] = None
        return self._bases[key]

    @staticmethod
    def _side(side: Any, basis: Any) -> Any:
        """The value of one side given the facts, when the facts fix it (else None)."""
        numerator, denominator = sp.fraction(sp.together(side))
        try:
            top = sp.expand(basis.reduce(sp.expand(numerator))[1])
            bottom = sp.expand(basis.reduce(sp.expand(denominator))[1])
        except (sp.PolynomialError, ValueError, TypeError):
            return None
        if top.is_number and bottom.is_number and bottom != 0:
            return sp.nsimplify(top / bottom)
        return None

    def _solutions(self, basis: Any, gens: tuple[Any, ...]) -> list[dict[Any, Any]] | None:
        """The finitely many points a zero-dimensional basis fixes (bounded), or None."""
        key = (tuple(basis.exprs), gens)
        if key not in self._points:
            eliminant = sp.Poly(basis.exprs[-1], *gens)
            if eliminant.total_degree() > MAX_ELIMINANT_DEGREE or any(
                    sp.Poly(e, *gens).total_degree() > MAX_ELIMINANT_DEGREE for e in basis.exprs):
                self._points[key] = None
                return None
            try:
                points = sp.solve(list(basis.exprs), list(gens), dict=True)
            except (NotImplementedError, sp.PolynomialError, ValueError, TypeError):
                points = None
            if points is not None and (not points or len(points) > MAX_POINTS
                                       or any(set(p) != set(gens) for p in points)):
                points = None
            self._points[key] = points
        return self._points[key]

    def _seeds(self, points: list[dict[Any, Any]] | None) -> list[dict[Any, Any]]:
        """Points in the claim's own letters (t with v = t² back to v = t²), real ones only."""
        back = {square.base: (original, square) for original, square in self._swap.items()}
        out = []
        for point in points or []:
            seed: dict[Any, Any] = {}
            for symbol, value in point.items():
                if symbol in back:
                    seed[back[symbol][0]] = value ** 2
                else:
                    seed[symbol] = value
            if all(_exact_real(v) for v in seed.values()):
                out.append(seed)
        return out

    def _at_points(self, basis: Any, gens: tuple[Any, ...], numerator: Any, denominator: Any, lhs: Any,
                   rhs: Any) -> _Decision | None:
        points = self._solutions(basis, gens)
        if points is None:
            return None
        points = self._in_domain(points)
        if not points:
            return None  # no point satisfies the stated restrictions and guards: nothing is certified
        false_at, values = 0, []
        for point in points:
            if _numeric_zero(denominator.xreplace(point)) is not False:
                continue
            zero = _numeric_zero(numerator.xreplace(point))
            if zero is None:
                return None
            if zero:
                return None  # true at one of the values: not a certain refutation
            false_at += 1
            values.append((point, sp.radsimp(lhs.xreplace(point)), sp.radsimp(rhs.xreplace(point))))
        if not false_at:
            return None
        left = values[0][1] if all(sp.simplify(v[1] - values[0][1]) == 0 for v in values) else None
        right = values[0][2] if all(sp.simplify(v[2] - values[0][2]) == 0 for v in values) else None
        return _Decision("refuted", certified=True, detail=f"false at all {false_at} values fixed by the facts",
                         left_value=left, right_value=right, witness=dict(values[0][0]),
                         at_witness=(values[0][1], values[0][2]), seeds=self._seeds([v[0] for v in values]))

    def _in_domain(self, points: list[dict[Any, Any]]) -> list[dict[Any, Any]] | None:
        """The points where every stated restriction, domain guard and integer domain holds exactly. A restriction
        that shares letters with a point but is not fixed by it cannot be checked: then nothing is certified (None)."""
        restrictions, integers = self.domain
        back = {square.base: original for original, square in self._swap.items()}  # t (√v) → v = t²
        kept = []
        for point in points:
            full = dict(point)
            for t, v in back.items():
                if t in point:
                    full[v] = point[t] ** 2
            letters = set(full)
            valid = True
            for restriction in restrictions:
                symbols = restriction.expr.free_symbols
                if not symbols & letters:
                    continue
                if not symbols <= letters:
                    return None
                if _sign_ok(restriction.expr.xreplace(full), restriction.rel) is not True:
                    valid = False
                    break
            if valid and any(s.name in integers and not (value.is_Integer if value.is_number else False)
                             for s, value in full.items()):
                valid = False
            if valid:
                kept.append(point)
        return kept

    @staticmethod
    def _not_identity(lhs: Any, rhs: Any, difference: Any, polys: list[Any], used: list[_Fact], linear: bool,
                      swap: dict[Any, Any]) -> _Decision:
        """No certificate. Look for a point (satisfying linear facts) where the two sides differ."""
        decision = _Decision("not_identity", detail="not an identity", difference=difference, facts=used,
                             linear_facts_only=linear)
        if not linear:
            return decision
        symbols = sorted((lhs.free_symbols | rhs.free_symbols | set().union(*(p.free_symbols for p in polys)))
                         if polys else (lhs.free_symbols | rhs.free_symbols), key=str)
        solved: dict[Any, Any] = {}
        if polys:
            try:
                solution = sp.solve(polys, symbols, dict=True)
            except (NotImplementedError, ValueError, TypeError):
                return decision
            if len(solution) != 1:
                return decision
            solved = solution[0]
        free = [s for s in symbols if s not in solved]
        candidates = [2, 3, 5, 7, 4, 6, 11, 13, 1]
        for k, combo in enumerate(product(candidates, repeat=len(free))):
            if k >= WITNESS_TRIES:
                break
            point = dict(zip(free, (sp.Integer(c) for c in combo), strict=True))
            point.update({s: v.xreplace(point) for s, v in solved.items()})
            left, right = lhs.xreplace(point), rhs.xreplace(point)
            if left.has(sp.zoo, sp.nan) or right.has(sp.zoo, sp.nan) or left.free_symbols or right.free_symbols:
                continue
            if _numeric_zero(left - right) is False:
                back = {t: v for t, v in point.items()}
                for original, square in swap.items():
                    base = square.base
                    if base in point:
                        back[original] = point[base] ** 2
                        back.pop(base, None)
                decision.witness = back
                decision.left_value, decision.right_value = sp.nsimplify(left), sp.nsimplify(right)
                return decision
        return decision


def _guard_restrictions(guards: list[tuple[str, Any]], where: str, source: str
                        ) -> tuple[list[_Restriction], set[str]]:
    """Domain guards of written expressions as restrictions (provenance: where they were written, and why), and the
    letters of guards that cannot be represented (a variable exponent, a root of unknown index): those are opaque."""
    out: list[_Restriction] = []
    unsupported: set[str] = set()
    seen: set[tuple[str, Any]] = set()
    for kind, expr in guards:
        if kind == "unsupported":
            unsupported |= {s.name for s in expr.free_symbols}
            continue
        rel = "!=" if kind == "nonzero" else ">="
        if (rel, expr) in seen:
            continue
        seen.add((rel, expr))
        names = {s: _display(s.name) for s in expr.free_symbols}
        symbol, why = ("\\ne", "mẫu số") if rel == "!=" else ("\\ge", "biểu thức dưới căn")
        out.append(_Restriction(expr, rel, f"${_latex(expr, names)} {symbol} 0$ ({where}, {why})", source))
    return out, unsupported


# --- bounded, exact counterexamples under the stated conditions -------------------------------------------------------

MAX_WITNESS_VARIABLES = 6
MAX_WITNESS_POINTS = 120  # grid points tried for the free letters
MAX_WITNESS_WORK = 400  # candidate points fully verified
MAX_WITNESS_ROOT_DEGREE = 4  # a premise is solved for one letter only through exact rational roots of this degree
# 0 and 1 first would often hit degenerate points; small integers first, then fractions (the old candidates' order).
WITNESS_GRID = (sp.Integer(2), sp.Integer(3), sp.Integer(5), sp.Rational(1, 2), sp.Integer(7), sp.Integer(4),
                sp.Rational(3, 2), sp.Integer(6), sp.Integer(1), sp.Rational(1, 3), sp.Integer(11), sp.Rational(2, 3))


@dataclass
class _Search:
    outcome: str  # found | none | incomplete | limit
    detail: str
    point: dict[Any, Any] = field(default_factory=dict)
    left: Any = None
    right: Any = None
    verified: list[str] = field(default_factory=list)  # every condition re-checked exactly at the point
    premises: list[_Fact] = field(default_factory=list)
    restrictions: list[_Restriction] = field(default_factory=list)

    def record(self) -> dict[str, Any]:
        return {"outcome": self.outcome, "detail": self.detail,
                "point": {_display(k.name): str(v) for k, v in sorted(self.point.items(), key=lambda i: str(i[0]))},
                "verified": self.verified, "premises": [f"{f.shown} [{f.source}]" for f in self.premises],
                "restrictions": [f"{r.shown} [{r.source}]" for r in self.restrictions]}


def _special_bases(expr: Any) -> tuple[list[Any], list[Any]]:
    """Denominators (bases of negative powers) and radicands (bases of fractional powers) written in `expr`."""
    denominators, radicands = [], []
    for power in sp.preorder_traversal(expr):
        if isinstance(power, sp.Pow) and power.exp.is_Rational:
            if power.exp < 0:
                denominators.append(power.base)
            if not power.exp.is_Integer:
                radicands.append(power.base)
    return denominators, radicands


def _sign_ok(value: Any, rel: str) -> bool | None:
    """Exact check of `value rel 0`; None when it cannot be decided exactly."""
    zero = _numeric_zero(value)
    if zero is None or value.has(sp.zoo, sp.nan, sp.oo, -sp.oo) or value.free_symbols:
        return None
    if rel == "!=":
        return not zero
    if zero:
        return rel == ">="
    try:
        positive = bool(sp.N(value, 50) > 0)
    except TypeError:
        return None
    return positive


def _exact_real(value: Any) -> bool:
    """A finite real number given exactly (rational or algebraic in radicals), never a float or a complex value."""
    return bool(value.is_number) and not value.has(sp.Float, sp.I, sp.zoo, sp.nan, sp.oo, -sp.oo) and \
        value.is_real is True


def _verify_point(point: dict[Any, Any], lhs: Any, rhs: Any, premises: list[_Fact],
                  restrictions: list[_Restriction], integers: set[str],
                  allow_algebraic: bool = False) -> tuple[bool, list[str], Any, Any]:
    """Re-check EVERYTHING exactly at a candidate point: rational coordinates (exact real algebraic ones when
    `allow_algebraic`, for points the facts themselves fix, e.g. x = √2), integers where stated, every premise
    equation, every restriction, every denominator and radicand of the claim and the premises, and that the two
    sides are finite reals that differ. Returns (valid, the checks written out, left value, right value)."""
    shown: list[str] = []
    for symbol, value in point.items():
        exact = value.is_Rational or (allow_algebraic and _exact_real(value))
        if not exact or (symbol.name in integers and not value.is_Integer):
            return False, [], None, None
    expressions = [lhs, rhs] + [side for f in premises for side in (f.lhs, f.rhs) if side is not None] + \
        [r.expr for r in restrictions]
    for expr in expressions:
        denominators, radicands = _special_bases(expr)
        for base in denominators:
            if _sign_ok(base.xreplace(point), "!=") is not True:
                return False, [], None, None
        for base in radicands:
            if _sign_ok(base.xreplace(point), ">=") is not True:
                return False, [], None, None
    for fact in premises:
        sides = (fact.lhs, fact.rhs) if fact.lhs is not None else (fact.poly, sp.Integer(0))
        left, right = sides[0].xreplace(point), sides[1].xreplace(point)
        if left.free_symbols or right.free_symbols or _numeric_zero(left - right) is not True:
            return False, [], None, None
        shown.append(f"{fact.shown}: ${_latex(left, {})} = {_latex(right, {})}$")
    for restriction in restrictions:
        value = restriction.expr.xreplace(point)
        if _sign_ok(value, restriction.rel) is not True:
            return False, [], None, None
        shown.append(f"{restriction.shown}: đúng")
    left, right = lhs.xreplace(point), rhs.xreplace(point)
    if not (_exact_real(left) and _exact_real(right)) or _numeric_zero(left - right) is not False:
        return False, [], None, None
    return True, shown, sp.radsimp(left), sp.radsimp(right)


def _real_roots(value: Any, symbol: Any) -> list[Any]:
    """Exact real roots of a univariate polynomial of bounded degree: rational roots for rational coefficients,
    otherwise roots in radicals (only real ones). Empty when the degree is over the bound or nothing is exact."""
    try:
        poly = sp.Poly(value, symbol)
    except sp.PolynomialError:
        return []
    if not 1 <= poly.degree() <= MAX_WITNESS_ROOT_DEGREE:
        return []
    if all(c.is_Rational for c in poly.all_coeffs()):
        return sorted(poly.ground_roots(), key=lambda r: (abs(r), r))
    try:
        roots = [r for r in sp.solve(poly.as_expr(), symbol) if _exact_real(r)]
    except (NotImplementedError, ValueError, TypeError):
        return []
    return sorted(roots, key=lambda r: (abs(sp.N(r)), sp.N(r)))


def _counterexample(lhs: Any, rhs: Any, facts: list[_Fact], restrictions: list[_Restriction], integers: set[str],
                    opaque: set[str], required: list[_Restriction] | None = None, *,
                    always: list[_Fact] | None = None, always_restrictions: list[_Restriction] | None = None,
                    seeds: list[dict[Any, Any]] | None = None, check_opaque: bool = True) -> _Search:
    """A point satisfying every applicable premise and restriction where the two sides differ. Bounded and
    deterministic: optional exact SEEDS (points the facts themselves fix) come first, then the free letters run over a
    small rational grid; each premise is solved for one letter through its exact real roots, in whatever order leaves
    it with one unknown. `facts`/`restrictions` count when connected to the claim through shared letters; `always` and
    `always_restrictions` count unconditionally (a disconnected condition may still make the problem infeasible).
    Nothing found means INCONCLUSIVE, never confirmed and never "inconsistent"."""
    # The claim's own domain guards are always required, and their letters always searched, even when simplification
    # removed them from both sides ("(x-2)/(x-2)·y = y": x is still there, and x ≠ 2).
    stated: list[_Restriction] = list(dict.fromkeys([*(required or []), *(always_restrictions or [])]))
    premises: list[_Fact] = list(dict.fromkeys(always or []))
    variables = set(lhs.free_symbols | rhs.free_symbols).union(*(r.expr.free_symbols for r in stated),
                                                                *(f.poly.free_symbols for f in premises))
    changed = True
    while changed:
        changed = False
        for fact in facts:
            if fact not in premises and fact.poly.free_symbols & variables:
                premises.append(fact)
                variables |= fact.poly.free_symbols
                changed = True
        for restriction in restrictions:
            if restriction not in stated and restriction.expr.free_symbols & variables:
                stated.append(restriction)
                variables |= restriction.expr.free_symbols
                changed = True
    unread = sorted({s.name for s in variables} & opaque)
    if unread and check_opaque:
        return _Search("incomplete", "constraints not fully read: " + ", ".join(_display(n) for n in unread),
                       premises=premises, restrictions=stated)
    if len(variables) > MAX_WITNESS_VARIABLES or len(premises) > MAX_FACTS:
        return _Search("limit", f"{len(variables)} letters, {len(premises)} premises: over the search bound",
                       premises=premises, restrictions=stated)
    if any(f.source == "equation" for f in premises) and not seeds:
        return _Search("incomplete", "an equation of the problem is involved", premises=premises,
                       restrictions=stated)
    rooted = {p.base for p in (lhs.atoms(sp.Pow) | rhs.atoms(sp.Pow))
              if p.base.is_Symbol and p.exp.is_Rational and p.exp.q == 2}

    def solving_for(fixed: set[Any]) -> list[tuple[_Fact, Any]]:
        out, taken = [], set(fixed)
        for fact in premises:
            options = sorted((sp.degree(fact.poly, s), s.name, s) for s in fact.poly.free_symbols if s not in taken)
            options = [o for o in options if 1 <= o[0] <= MAX_WITNESS_ROOT_DEGREE]
            symbol = options[0][2] if options else None
            if symbol is not None:
                taken.add(symbol)
            out.append((fact, symbol))
        return out

    def solve(solving: list[tuple[_Fact, Any]], pending: tuple[int, ...],
              point: dict[Any, Any]) -> Iterator[dict[Any, Any]]:
        if not pending:
            yield point
            return
        for i in pending:  # the first premise that is decided or has exactly its own letter left
            fact, symbol = solving[i]
            value = sp.expand(fact.poly.xreplace(point))
            unknown = value.free_symbols
            rest = tuple(j for j in pending if j != i)
            if not unknown:
                if _numeric_zero(value) is True:
                    yield from solve(solving, rest, point)
                return
            if symbol is not None and unknown == {symbol}:
                for root in _real_roots(value, symbol)[:2]:
                    yield from solve(solving, rest, {**point, symbol: root})
                return
        return  # no premise can be solved with what is known

    work, tried = 0, 0
    for seed in [*(seeds or []), {}]:
        seed = {k: v for k, v in seed.items() if k in variables}
        solving = solving_for(set(seed))
        taken = {sym for _, sym in solving if sym is not None}
        free = sorted(variables - taken - set(seed), key=str)
        grids = [[g ** 2 if s in rooted else g for g in WITNESS_GRID if s.name not in integers or g.is_Integer]
                 for s in free]
        for combo in product(*grids):
            tried += 1
            if tried > MAX_WITNESS_POINTS:
                return _Search("none", f"no verified point among the first {MAX_WITNESS_POINTS} candidates",
                               premises=premises, restrictions=stated)
            for point in solve(solving, tuple(range(len(solving))), {**seed, **dict(zip(free, combo, strict=True))}):
                work += 1
                if work > MAX_WITNESS_WORK:
                    return _Search("limit", "verification work limit reached", premises=premises,
                                   restrictions=stated)
                if set(point) != variables:
                    continue
                ok, shown, left, right = _verify_point(point, lhs, rhs, premises, stated, integers,
                                                       allow_algebraic=bool(seed))
                if ok:
                    return _Search("found", "every stated condition holds at this point and the two sides differ",
                                   point, left, right, shown, premises, stated)
    return _Search("none", "no verified point on the search grid", premises=premises, restrictions=stated)


# --- records ----------------------------------------------------------------------------------------------------------

@dataclass
class LinkCheck:
    part: str
    step: int | None  # None: the final answer
    claim: str  # "left = right" as written (LaTeX)
    kind: str  # numeric | value | identity
    outcome: str  # confirmed | refuted | not_identity | inconclusive
    certified: bool  # refuted with certainty: numbers, or the facts the solution itself states
    reportable: bool  # becomes an examiner note
    detail: str
    difference: str | None = None  # LaTeX of left − right (after definitions), when not zero
    left_value: str | None = None
    right_value: str | None = None
    witness: dict[str, str] = field(default_factory=dict)  # a point where the two sides differ
    at_witness: list[str] | None = None  # [left, right] at that point
    facts: list[str] = field(default_factory=list)
    definitions: list[str] = field(default_factory=list)
    why_not_reported: str | None = None
    # Provenance of every premise the decision used: {"shown", "source", "trusted"}; `conditional` when one of them is
    # an unverified assertion of the solution (the result then holds only if those assertions do).
    premises: list[dict[str, Any]] = field(default_factory=list)
    conditional: bool = False
    # The bounded counterexample search, when it ran: outcome found | none | incomplete | limit, and for "found" the
    # exact point with every condition re-checked at it.
    search: dict[str, Any] | None = None
    # The written CHAIN this link belongs to (2026-12-01, explanatory context only: it never changes `reportable`):
    # "id" (stable within the solution: part, step, chain number in the step), "index", "members" (as written, in
    # order), "member_count", "link" (1-based: members link and link + 1 are compared), "links", "first", "last",
    # "chains_in_step", and "endpoints": the SEPARATE assessment of first = last (see `_Reader.assess_endpoints`).
    chain: dict[str, Any] | None = None


@dataclass
class Analysis:
    checks: list[LinkCheck] = field(default_factory=list)
    unsupported: dict[str, int] = field(default_factory=dict)
    # "complete": the whole text was read; "timeout"/"error": `checks` holds what finished before it. Nothing here
    # ever says that a solution is valid.
    status: str = "complete"
    detail: str = ""
    seconds: float | None = None
    # The endpoint assessments run only AFTER every link was read (they can never delay or drop a link check):
    # "complete", "budget" (some skipped: time or chain limit), "timeout"/"error" (cut off), "" (none needed).
    endpoint_status: str = ""
    endpoint_seconds: float | None = None  # wall time of the endpoint phase (in the child, when bounded)

    def skip(self, reason: str, count: int = 1) -> None:
        self.unsupported[reason] = self.unsupported.get(reason, 0) + count

    def record(self) -> dict[str, Any]:
        return {"status": self.status, "detail": self.detail, "seconds": self.seconds,
                "endpoint_status": self.endpoint_status, "endpoint_seconds": self.endpoint_seconds,
                "checks": [asdict(c) for c in self.checks if c.outcome != "confirmed"],
                "confirmed": sum(c.outcome == "confirmed" for c in self.checks), "unsupported": self.unsupported}


# --- reading a solution -----------------------------------------------------------------------------------------------

_MODULUS = re.compile(r"\\[pb]?mod\s*\{?\s*(\d{1,10})|\(\s*mod\s*(\d{1,10})")
_BARE_LETTER = re.compile(r"\s*(?:[A-Za-z](?:_(?:\{\s*[A-Za-z0-9]{1,3}\s*\}|[A-Za-z0-9]))?|\\[A-Za-z]+'?)\s*")
_FUNCTION_HEAD = re.compile(r"\s*([A-Za-z])\s*\(\s*([a-z])\s*\)\s*")
_NAME_HEAD = re.compile(r"\s*(?:([A-Za-z])|\\(" + "|".join(sorted(_GREEK, key=len, reverse=True)) + r")('?))\s*")


@dataclass
class _Where:
    part: str
    step: int | None

    def text(self) -> str:
        part = f"ý {self.part} " if self.part else ""
        return f"{part}đáp số" if self.step is None else f"{part}bước {self.step}"


def _assignment(left_tex: str, right_tex: str, lhs: Any, rhs: Any) -> bool:
    """The value of a letter: a bare letter on one side, and a number or another bare letter on the other."""
    for letter, other_tex, other in ((left_tex, right_tex, rhs), (right_tex, left_tex, lhs)):
        if _BARE_LETTER.fullmatch(letter) and (not other.free_symbols or _BARE_LETTER.fullmatch(other_tex)):
            return True
    return False


def _modular_shorthand(decision: _Decision, moduli: frozenset[int]) -> bool:
    left, right = decision.left_value, decision.right_value
    if left is None or right is None or not (left.is_Integer and right.is_Integer):
        return False
    return any((int(left) - int(right)) % m == 0 for m in moduli)


@dataclass
class _Step:
    """What holds inside one step: its case conditions (local facts) and the letters they constrain."""

    where: _Where
    contradiction: bool
    moduli: frozenset[int] = frozenset()  # moduli written in the part: "=" may stand for "≡" there
    local: list[_Fact] = field(default_factory=list)
    constrained: set[str] = field(default_factory=set)
    opaque: set[str] = field(default_factory=set)
    local_restrictions: list[_Restriction] = field(default_factory=list)
    # every restriction, membership and domain word of the CURRENT sentence, read before any of its claims: a
    # trailing "với $x > 0$" or "với $x$ nguyên" restricts the claims written before it, too
    sentence_restrictions: list[_Restriction] = field(default_factory=list)
    chains: int = 0  # chains read so far in this step (their number is part of the chain id)

    def new_case(self) -> None:
        """A new case starts: the previous case's conditions no longer hold (the letters stay constrained)."""
        self.local = []
        self.local_restrictions = []


MAX_CHAIN_MEMBERS = 12  # members kept in a check's chain context (the count is always kept)
MAX_ENDPOINT_CHAINS = 8  # chains whose endpoints are assessed per solution (those with a reportable link only)
ENDPOINT_BUDGET_SECONDS = 1.0  # wall time for all endpoint assessments, started only after every link was read


def _clip(text: str) -> str:
    return text if len(text) <= MAX_MEMBER_CHARS else text[:MAX_MEMBER_CHARS] + "…"


@dataclass
class _EndpointJob:
    """What is needed to assess a chain's first = last SEPARATELY, captured when the chain is read: the facts stated
    BEFORE the chain (never its own links, whatever they decided), the restrictions, domains and opacity in force."""

    id: str
    checks: list[LinkCheck]
    first: tuple[Any, list[str], list[tuple[str, Any]]] | None
    last: tuple[Any, list[str], list[tuple[str, Any]]] | None
    where: str
    facts: list[_Fact]
    restrictions: list[_Restriction]
    trusted_facts: list[_Fact]
    trusted_restrictions: list[_Restriction]
    integers: set[str]
    trusted_integers: frozenset[str]
    opaque: set[str]
    root_opaque: set[str]
    chain_domain: list[_Restriction]
    chain_unsupported: set[str]
    equations: tuple[_Fact, ...]
    moduli: frozenset[int]


class _Reader:
    def __init__(self, analysis: Analysis) -> None:
        self.analysis = analysis
        self.decider = _Decider()
        self.links = 0
        self.jobs: list[_EndpointJob] = []  # chains with three or more members and a reportable link

    # members -----------------------------------------------------------------------------------------------
    def member(self, tex: str, scope: _Scope) -> tuple[Any, list[str], list[tuple[str, Any]]] | None:
        """The member as a SymPy expression with defined names and functions replaced, the definitions used, and the
        DOMAIN GUARDS of what is written (taken while parsing, before any simplification; a definition's guards come
        with every use of its name, even when the name cancels)."""
        guards: list[tuple[str, Any]] = []
        try:
            lexer = _lexer(tex, scope.functions)
            tokens = lexer.read()
            value = _expression(tokens, guards)
        except Unreadable as exc:
            self.analysis.skip(f"unreadable member: {str(exc).split(' ')[0] or 'unreadable'}")
            return None
        shown = [scope.functions[f][2] for f in dict.fromkeys(lexer.applied)]
        written = {t.text for t in tokens if t.kind == "name"}  # names as WRITTEN, not as left after simplification
        defined = sorted(n for n in written if n in scope.names)
        if defined:
            substitution = {sp.Symbol(k): d.value for k, d in scope.names.items()}
            value = value.xreplace(substitution)
            guards = [(kind, e.xreplace(substitution)) for kind, e in guards]
            for name in defined:
                guards.extend(scope.names[name].guards)
            shown += [scope.names[k].shown for k in defined if scope.names[k].shown not in shown]
        return value, shown, guards

    # definitions ----------------------------------------------------------------------------------------------
    def define(self, head: str, body: str, scope: _Scope, where: str, defining: bool) -> bool:
        function = _FUNCTION_HEAD.fullmatch(head)
        if function:
            letter, variable = function.groups()
            if letter in scope.functions:
                return False  # never redefined: a later "P(x) = …" is a claim about P
            try:
                tokens = _lexer(body, scope.functions).read()
                _expression(tokens)
            except Unreadable:
                return False
            scope.functions[letter] = (variable, tokens, f"${letter}({variable}) = {_clean(body)}$ ({where})")
            return True
        name = _NAME_HEAD.fullmatch(head)
        if not name:
            return False
        letter, greek, prime = name.groups()
        ident = _ident(letter) if letter else _ident(greek + ("p" if prime else ""))
        if letter and letter.islower() and not defining:
            return False
        if ident in scope.names or ident in scope.seen:
            # Never redefined, and a letter already in use is not a new name: "Đặt a = 2m" or "Đặt $a = u + v$" for
            # the problem's a is a change of variable (a fact), not a definition.
            return False
        parsed = self.member(body, scope)
        if parsed is None:
            return False
        value, _, guards = parsed
        if ident in {s.name for s in value.free_symbols}:
            return False  # "x = x + 1" is not a definition
        scope.names[ident] = _Definition(value, f"${_display(ident)} = {_clean(body)}$ ({where})", tuple(guards))
        # The defined expression exists only on its domain: that is a standing restriction from here on, also for
        # claims that never mention the name ("Xét $Q = \\frac{(x-2)y}{x-2}$" means x ≠ 2).
        restrictions, unsupported = _guard_restrictions(guards, where, "hypothesis" if where == "đề bài"
                                                        else "substitution")
        scope.restrictions.extend(restrictions)
        scope.opaque |= unsupported
        return True

    # the problem ----------------------------------------------------------------------------------------------
    def problem(self, text: str) -> _Scope:
        scope = _Scope()
        carried = ""  # the words of an unfinished sentence (ended by ":", ";" or a line break) govern what follows
        in_part = False  # after "a)", "2)": a hypothesis holds only in its part ("b) Cho $m = 3$."), like a case
        group: dict[str, Any] = {"letters": set(), "lists": []}  # the sentence group the carry spans
        for sentence in _sentences(text):
            words = re.sub(r"⟨\d+⟩", " ", sentence.text)
            if _PROBLEM_PART.match(words):
                carried, in_part = "", True
                group = {"letters": set(), "lists": []}
            elif _PROBLEM_NUMBER.match(words):
                carried = ""
                group = {"letters": set(), "lists": []}
            self._qualifiers(sentence, scope, group, "đề bài")
            whole = carried + " " + words
            roots = bool(_PROBLEM_ROOTS.search(whole))
            before = re.split(r"⟨\d+⟩", sentence.text)
            for k, segment in enumerate(sentence.math):
                role = _problem_role(carried + " " + " ".join(before[:k + 1]), whole)
                chains, skipped = _chains(segment)
                if skipped or roots:
                    scope.constrained |= _raw_idents(segment)
                if roots:
                    scope.root_opaque |= _raw_idents(segment)  # roots of an equation: not represented as premises
                # Every readable inequality of the problem is a restriction a counterexample must satisfy (more
                # restrictions only shrink the search); alternatives ("hoặc") are not represented.
                if _DISJUNCTION.search(whole):
                    scope.opaque |= _raw_idents(segment) if _inequality_rows(segment).triples else set()
                else:
                    self._restrictions(segment, scope, scope.restrictions, scope.opaque, "đề bài", "hypothesis")
                self._domain(before[k], before[k + 1] if k + 1 < len(before) else "", segment, scope)
                for chain in chains:
                    body = chain.members[1]
                    value_only = role in ("goal", "requested", "case") and _BARE_VALUE.fullmatch(body)
                    start = 1 if not value_only and self.define(chain.members[0], body, scope, "đề bài",
                                                                defining=role == "definition") else 0
                    rest = chain.members[start:]
                    if role == "definition" and not start:
                        # "Đặt $n^2 - m = a$", "Đặt $x = 2t$" (a letter in use): a stipulated relation, read as the
                        # rest of its sentence reads it.
                        role = "equation" if roots else "goal" if _PROBLEM_GOAL.search(whole) else "hypothesis"
                    if role == "hypothesis" and in_part:
                        role = "case"
                    if role in ("requested", "case"):
                        # Not a fact: nothing is assumed from it, its letters count as constrained.
                        if len(rest) >= 2:
                            self.analysis.skip(f"problem: {role} condition, not assumed")
                        scope.constrained |= _raw_idents(" ".join(rest))
                        scope.opaque |= _raw_idents(" ".join(rest))
                        continue
                    if role in ("goal", "equation") or chain.alternatives:
                        if role == "equation":
                            scope.constrained |= _raw_idents(" ".join(rest))
                            scope.root_opaque |= _raw_idents(" ".join(rest))
                            if not chain.alternatives:
                                equations: list[_Fact] = []
                                self._hypotheses(rest, scope, equations, "đề bài", "equation")
                                scope.equations += tuple(equations)
                        elif chain.alternatives:
                            scope.opaque |= _raw_idents(" ".join(rest))
                        continue
                    self._hypotheses(rest, scope, scope.facts, "đề bài")
                scope.seen |= _raw_idents(segment)
            carried = "" if sentence.text.rstrip().endswith((".", "?", "!")) else whole
            if not carried:
                group = {"letters": set(), "lists": []}
        scope.trusted_integers = set(scope.integers)
        return scope

    def _hypotheses(self, members: list[str], scope: _Scope, into: list[_Fact], where: str,
                    source: str = "hypothesis") -> None:
        parsed = [self.member(m, scope) for m in members]
        for a, b in pairwise(parsed):
            if a is None or b is None:
                scope.constrained |= _raw_idents(" ".join(members))
                scope.opaque |= _raw_idents(" ".join(members))
                continue
            self._add_fact(a[0], b[0], scope, into, where, source, guards=a[2] + b[2])

    def _add_fact(self, lhs: Any, rhs: Any, scope: _Scope, into: list[_Fact], where: str,
                  source: str = "hypothesis", opaque: set[str] | None = None,
                  guards: list[tuple[str, Any]] | None = None,
                  restrict_into: list[_Restriction] | None = None) -> None:
        opaque = scope.opaque if opaque is None else opaque
        # The equality holds only where its written members are defined: those guards are restrictions too, kept
        # even when the equality itself simplifies away ("$\frac{x-2}{x-2} = 1$" still says x ≠ 2).
        restrictions, unsupported = _guard_restrictions(guards or [], where, source)
        (scope.restrictions if restrict_into is None else restrict_into).extend(restrictions)
        opaque |= unsupported
        symbols = {s.name for s in (lhs.free_symbols | rhs.free_symbols)}
        try:
            poly = _fact_poly(lhs, rhs)
        except Exception:  # not read as a fact: its letters count as constrained
            poly = None
        if poly is None:
            try:  # cheap on purpose (bounded work); a tautology it misses only leaves the letters opaque
                tautology = bool(sp.expand(lhs - rhs) == 0)
            except Exception:
                tautology = False
            if not tautology:
                scope.constrained |= symbols
                opaque |= symbols  # a constraint that is not represented
            return
        linear = sp.Poly(poly, *sorted(poly.free_symbols, key=str)).total_degree() <= 1
        if not linear:
            scope.constrained |= symbols  # represented exactly: not opaque
        names = {s: _display(s.name) for s in lhs.free_symbols | rhs.free_symbols}
        into.append(_Fact(poly, f"${_latex(lhs, names)} = {_latex(rhs, names)}$ ({where})", linear, source, lhs, rhs))

    def _restrictions(self, segment: str, scope: _Scope, into: list[_Restriction], opaque: set[str], where: str,
                      source: str) -> None:
        """The segment's inequalities and memberships as exact restrictions; what cannot be read makes its letters
        opaque (no counterexample is then claimed for them)."""
        rows = _inequality_rows(segment)
        opaque |= rows.unread
        scope.integers |= rows.integers
        for left_tex, rel, right_tex in rows.triples:
            left, right = self.member(left_tex, scope), self.member(right_tex, scope)
            if left is None or right is None:
                opaque |= _raw_idents(left_tex + " " + right_tex)
                continue
            guarded, unsupported = _guard_restrictions(left[2] + right[2], where, source)
            into.extend(guarded)
            opaque |= unsupported
            if rel in ("<", "<="):
                expr, rel = right[0] - left[0], {"<": ">", "<=": ">="}[rel]
            else:
                expr = left[0] - right[0]
            if not expr.free_symbols:
                continue
            symbol = {">": ">", ">=": "\\ge", "!=": "\\ne"}[rel]
            names = {s: _display(s.name) for s in expr.free_symbols}
            into.append(_Restriction(expr, rel, f"${_latex(expr, names)} {symbol} 0$ ({where})", source))

    def _domain(self, before: str, after: str, segment: str, scope: _Scope, where: str = "đề bài",
                into: list[_Restriction] | None = None) -> None:
        """Domain words next to a bare list of letters ("$a, b, c$ là các số thực dương")."""
        if not _bare_list(segment):
            return
        names = [s.strip() for s in re.split(r",|;", segment)]
        letters = _raw_idents(segment)
        flags, unread = _domain_flags(before + " " + after)
        self._apply_domain(names, letters, flags, unread, scope, where, into)

    def _apply_domain(self, names: list[str], letters: set[str], flags: set[str], unread: bool, scope: _Scope,
                      where: str, into: list[_Restriction] | None) -> None:
        if unread:
            scope.opaque |= letters
        if "integer" in flags:
            scope.integers |= letters
        for name in (n for n in names if n):
            parsed = self.member(name, scope)
            if parsed is None or not parsed[0].is_Symbol:
                scope.opaque |= _raw_idents(name)
                continue
            for flag, (rel, sign) in {"positive": (">", 1), "nonnegative": (">=", 1), "negative": (">", -1),
                                      "nonzero": ("!=", 1)}.items():
                if flag in flags:
                    shown = {">": "> 0" if sign > 0 else "< 0", ">=": "\\ge 0", "!=": "\\ne 0"}[rel]
                    (scope.restrictions if into is None else into).append(
                        _Restriction(sign * parsed[0], rel, f"${name} {shown}$ ({where})",
                                     "domain" if where == "đề bài" else "assertion"))

    def _qualifiers(self, sentence: _Sentence, scope: _Scope, group: dict[str, Any], where: str,
                    into: list[_Restriction] | None = None) -> None:
        """Domain words NOT next to a bare list of letters. Supported: "(và) đều / cùng / cũng là … <domain>" for the
        letter lists of the same sentence group ("Cho hai số $x, y$ thỏa mãn $… = 0$ và đều là số nguyên"). Any other
        such qualifier has an unresolved scope: every letter of the group becomes opaque (no counterexample)."""
        chunks = re.split(r"⟨\d+⟩", sentence.text)
        lists = {k for k, segment in enumerate(sentence.math) if _bare_list(segment)}
        group["letters"] |= set().union(*(_raw_idents(m) for m in sentence.math)) if sentence.math else set()
        group["lists"].extend(sentence.math[k] for k in sorted(lists))
        for i, chunk in enumerate(chunks):
            if i in lists or (i - 1) in lists or not _QUALIFIER.search(chunk):
                continue  # next to a letter list: read by _domain
            flags, unread = _domain_flags(chunk)
            if flags and not unread and _ALL_ARE.search(chunk) and group["lists"]:
                for segment in group["lists"]:
                    names = [s.strip() for s in re.split(r",|;", segment)]
                    self._apply_domain(names, _raw_idents(segment), flags, False, scope, where, into)
            else:
                scope.opaque |= group["letters"]
                group["unresolved"] = True

    # a part ---------------------------------------------------------------------------------------------------
    def part(self, label: str, steps: list[str], final: str, base: _Scope) -> Iterator[LinkCheck]:
        scope = base.copy()
        written = (next(g for g in m.groups() if g) for m in _MODULUS.finditer(" ".join([*steps, final])))
        moduli = frozenset(int(m) for m in written if 2 <= int(m) <= 10**9)
        case_mark: int | None = None  # number of facts stated before the part's first case label
        restriction_mark: int | None = None
        for index, text in [*enumerate(steps, start=1), (None, final)]:
            step = _Step(_Where(label, index), contradiction=bool(_CONTRADICTION.search(_MATH.sub(" ", text))),
                         moduli=moduli)
            pending_case = False  # "TH1:", "Thử bộ khác:" — the next sentence opens with the case condition
            found: list[LinkCheck] = []
            # A phrase ending with ":" governs the sentence after it when it states a goal, a retraction, a definition
            # or alternatives ("Ta cần chứng minh:"). Its condition words do not carry ("Biến đổi để xuất hiện …:").
            carried: dict[str, bool] = {}
            group: dict[str, Any] = {"letters": set(), "lists": []}
            for sentence in _sentences(text):
                words = sentence.text
                plain = re.sub(r"⟨\d+⟩", " ", words)
                # Before any claim of this sentence: its inequalities, memberships, domain words and qualifiers
                # (trailing ones included) restrict every claim in it; unresolved qualifiers make letters opaque.
                step.sentence_restrictions = []
                chunks = re.split(r"⟨\d+⟩", words)
                for k, segment in enumerate(sentence.math):
                    self._restrictions(segment, scope, step.sentence_restrictions, step.opaque, step.where.text(),
                                       "sentence")
                    self._domain(chunks[k], chunks[k + 1] if k + 1 < len(chunks) else "", segment, scope,
                                 step.where.text(), step.sentence_restrictions)
                self._qualifiers(sentence, scope, group, step.where.text(), step.sentence_restrictions)
                inherited, carried = carried, {}
                if words.rstrip().endswith(":"):
                    carried = {"retract": bool(_RETRACT.search(plain)), "goal": bool(_GOAL.search(plain)),
                               "defining": bool(_DEFINING.search(plain)),
                               "alternatives": bool(_DISJUNCTION.search(plain))}
                if not sentence.math:
                    pending_case = bool(_PENDING_CASE.search(plain)) and words.rstrip().endswith(":")
                    if pending_case:
                        step.new_case()
                    if _CASE_LABEL.search(plain):
                        # A new case of a case analysis: what the previous cases stated no longer holds.
                        if case_mark is None:
                            case_mark, restriction_mark = len(scope.facts), len(scope.restrictions)
                        del scope.facts[case_mark:]
                        del scope.restrictions[restriction_mark:]
                    continue
                flags = {
                    "retract": bool(_RETRACT.search(plain)),
                    "goal": bool(_GOAL.search(plain)),
                    "condition": bool(_CONDITION.search(plain)),
                    "defining": bool(_DEFINING.search(plain)),
                    "alternatives": bool(_DISJUNCTION.search(plain)),
                }
                flags = {k: v or inherited.get(k, False) for k, v in flags.items()}
                before = re.split(r"⟨\d+⟩", words)
                role = "condition" if pending_case else "claim"
                pending_case = False
                for k, segment in enumerate(sentence.math):
                    if _CASE.search(before[k]) and not _CONSEQUENCE.search(_CASE.split(before[k])[-1]):
                        if role == "claim":
                            step.new_case()
                        role = "condition"
                    elif _CONSEQUENCE.search(before[k]):
                        role = "claim"
                    chains, skipped = _chains(segment)
                    if skipped:
                        self.analysis.skip("congruence, divisibility or set row", skipped)
                        (step.constrained if role == "condition" else scope.constrained).update(_raw_idents(segment))
                    # Inequalities and memberships: a case condition restricts its step only; anything else the
                    # solution writes restricts what follows (a counterexample must satisfy it). Unread: opaque.
                    if flags["alternatives"]:
                        rows = _inequality_rows(segment)
                        if rows.triples or rows.unread:
                            scope.opaque |= _raw_idents(segment)
                    elif role == "condition":
                        self._restrictions(segment, scope, step.local_restrictions, step.opaque, step.where.text(),
                                           "case")
                    else:
                        self._restrictions(segment, scope, scope.restrictions, scope.opaque, step.where.text(),
                                           "assertion")
                    # "Gọi $x, y$ là các số nguyên dương …": domain words of the solution restrict (or, unknown, make
                    # opaque) its letters for what follows
                    self._domain(before[k], before[k + 1] if k + 1 < len(before) else "", segment, scope,
                                 step.where.text())
                    for chain in chains:
                        if chain.premise:
                            step.new_case()
                        chain_role = "condition" if chain.premise else "claim" if chain.consequence else role
                        found.extend(self.chain(chain, chain_role, flags, step, scope))
                    scope.seen |= _raw_idents(segment)
            # Values the step gives its letters that the stated facts refute ("Kiểm tra: a = 0, b = 1, c = 5" when the
            # hypothesis does not hold there): the step explores a trial point, so nothing in it is reported.
            if any(c.outcome == "refuted" and c.why_not_reported == "value of a letter" for c in found):
                for check in found:
                    if check.reportable:
                        check.reportable, check.why_not_reported = False, "trial values contradict the stated facts"
            for check in found:
                if check.chain is not None:
                    check.chain["chains_in_step"] = step.chains
            yield from found

    def chain(self, chain: _Chain, role: str, flags: dict[str, bool], step: _Step,
              scope: _Scope) -> Iterator[LinkCheck]:
        members = chain.members
        where = step.where
        start = 0
        if role == "claim" and not flags["goal"] and not flags["retract"] and not flags["condition"] and \
                (flags["defining"] or not step.local) and \
                self.define(members[0], members[1], scope, where.text(), flags["defining"]):
            start = 1
        parsed = [self.member(m, scope) if k >= start else None for k, m in enumerate(members)]
        transformation = len(members) >= 3
        # A chain says all its members are equal where they are ALL defined: every link carries every member's guards
        # ("$\\frac{(z-1)y}{z-1} = y = 2y$": z ≠ 1 holds for the link y = 2y too).
        chain_guards = [g for m in parsed if m is not None for g in m[2]]
        # Chain context (explanatory only): which chain, which link, its endpoints. The facts stated BEFORE this chain
        # are kept for the endpoint assessment: never the chain's own links, which are stored as facts below when not
        # reported.
        step.chains += 1
        written = [m.strip() for m in members]
        context: dict[str, Any] = {
            "id": f"p{where.part or '-'}.s{where.step if where.step is not None else 'F'}.c{step.chains}",
            "index": step.chains, "members": [_clip(m) for m in written[:MAX_CHAIN_MEMBERS]],
            "member_count": len(members), "links": len(members) - 1, "first": _clip(written[0]),
            "last": _clip(written[-1]),
            # a two-member chain (or "A = e1 = e2" with A defined by e1): the link IS the endpoint comparison
            "endpoints": {"status": "this_link"} if len(members) - start <= 2 else
            {"status": "not_checked", "why": "assessed only for a chain with a reportable link"}}
        facts_before = list(scope.facts + step.local)
        trusted_before = [f for f in scope.facts if f.source in ("hypothesis", "substitution")] + step.local
        own: list[LinkCheck] = []
        for k in range(start, len(members) - 1):
            a, b = parsed[k], parsed[k + 1]
            if a is None or b is None:
                letters = _raw_idents(members[k] + " " + members[k + 1])
                (step.constrained if role == "condition" else scope.constrained).update(letters)
                (step.opaque if role == "condition" else scope.opaque).update(letters)
                continue
            (lhs, lhs_defs, lhs_guards), (rhs, rhs_defs, rhs_guards) = a, b
            variables = {s.name for s in lhs.free_symbols | rhs.free_symbols}
            # the link's own domain: where its WRITTEN members are defined (letters that simplification removed
            # included); a counterexample must lie inside it
            claim_domain, claim_unsupported = _guard_restrictions(chain_guards, where.text(), "claim")
            # Every condition a witness must satisfy: ALL trusted facts and restrictions in scope (the problem's
            # hypotheses and domains, substitutions, the active case) whether or not they share a letter with the
            # claim; other restrictions when connected (they only shrink the search).
            all_restrictions = scope.restrictions + step.local_restrictions + step.sentence_restrictions
            trusted_facts = [f for f in scope.facts if f.source in ("hypothesis", "substitution")] + step.local
            trusted_restrictions = [r for r in all_restrictions if r.source in TRUSTED_SOURCES]
            if role == "condition":
                if not chain.alternatives and not flags["alternatives"]:
                    self._add_fact(lhs, rhs, scope, step.local, where.text(), "case", step.opaque,
                                   guards=lhs_guards + rhs_guards, restrict_into=step.local_restrictions)
                else:
                    step.opaque |= variables
                step.constrained |= variables
                continue
            if flags["goal"] or flags["retract"]:
                self.analysis.skip("goal" if flags["goal"] else "retracted")
                scope.constrained |= variables
                continue
            if self.links >= MAX_LINKS:
                self.analysis.skip("link limit")
                continue
            self.links += 1
            # The kind is what is WRITTEN: "x^2 + 1 - x^2" is an expression in x even though its value is 1.
            left_letters = bool(lhs.free_symbols or lhs_defs or _raw_idents(members[k]))
            right_letters = bool(rhs.free_symbols or rhs_defs or _raw_idents(members[k + 1]))
            kind = "identity" if left_letters and right_letters else "value" if left_letters or right_letters \
                else "numeric"
            try:
                # points fixed by the facts count only where every stated restriction and domain guard holds
                # Excluding points fixed by the facts makes a refutation STRONGER, so only TRUSTED restrictions may
                # do it: the problem's hypotheses and domains, the active case, the claim's own written domain —
                # never a restriction or an integer domain the solution merely asserted.
                self.decider.domain = ([r for r in scope.restrictions + step.local_restrictions
                                        + step.sentence_restrictions + claim_domain if r.source in TRUSTED_SOURCES],
                                       frozenset(scope.trusted_integers))
                decision = self.decider.decide(lhs, rhs, scope.facts + step.local, scope.equations)
            except Exception as exc:  # a checker failure on one link: counted, never confirmed, reading goes on
                self.analysis.skip(f"checker error: {type(exc).__name__}")
                continue
            # A decision that used an unverified assertion of the solution holds only if that assertion does: a
            # confirmation is then only CONDITIONAL (a restatement can never certify itself), and a refutation is
            # reported as a contradiction with those statements, never as unconditional.
            conditional = any(f.source == "assertion" for f in decision.facts)
            if decision.outcome == "confirmed" and conditional:
                decision.outcome = "conditional"
                decision.detail += " (holds only if the solution's unverified statements do)"
            check = self._record(where, members[k], members[k + 1], kind, decision, lhs_defs + rhs_defs)
            check.conditional = conditional
            check.premises = [{"shown": f.shown, "source": f.source, "trusted": f.source != "assertion"}
                              for f in decision.facts[:MAX_FACTS]]
            asserted = not flags["condition"] and not step.contradiction and not chain.equivalence
            if not asserted or chain.alternatives or flags["alternatives"]:
                # an equation under discussion ("Gọi x là số sao cho …"), alternatives, a contradiction argument: its
                # letters are constrained by something not represented as a premise, for the rest of the part
                scope.opaque |= variables
            new_letters = _raw_idents(members[k] + " " + members[k + 1]) - scope.seen
            # "c = 25", "x = b": the value of a letter (a trial, a case, a renaming, a conclusion) — never reported, and
            # only a fact inside this step.
            assignment = not (lhs_defs or rhs_defs) and _assignment(members[k], members[k + 1], lhs, rhs)
            if decision.outcome == "refuted" and decision.certified:
                if step.contradiction:
                    check.why_not_reported = "proof by contradiction"
                elif kind != "numeric" and not asserted:
                    check.why_not_reported = "condition or equation under discussion"
                elif assignment:
                    check.why_not_reported = "value of a letter"
                elif flags["defining"]:
                    check.why_not_reported = "definition or change of variable"
                elif new_letters:
                    check.why_not_reported = "introduces a new letter"
                elif _modular_shorthand(decision, step.moduli):
                    check.why_not_reported = "\"=\" for \"≡\" in a modular solution"
                else:
                    check.reportable = True
            elif decision.outcome == "not_identity":
                reasons = []
                if not asserted:
                    reasons.append("not asserted")
                if not (transformation or lhs_defs or rhs_defs):
                    reasons.append("not a transformation")
                if kind != "identity":
                    reasons.append("value or equation")
                if new_letters:
                    reasons.append("introduces a new letter")
                if assignment:
                    reasons.append("value of a letter")
                if flags["defining"]:
                    reasons.append("definition or change of variable")
                if any((head := _FUNCTION_HEAD.fullmatch(m)) and head.group(1) in scope.functions and
                       head.group(2) != scope.functions[head.group(1)][0] for m in (members[k], members[k + 1])):
                    # "Đặt t = v²: P(t) = …": the function rewritten in a new variable, not its value at t
                    reasons.append("function written in another variable")
                if k == start and not lhs_defs and lhs.is_Symbol and _BARE_LETTER.fullmatch(members[k]):
                    # "Δ = (−199)² − 4·…" after "Tính biệt thức $\Delta$": a chain opening with a bare letter NAMES it
                    # (whether or not the letter was mentioned before); its first link is never searched
                    reasons.append("names a letter")
                if not reasons:
                    # An asserted TRANSFORMATION that is not an identity: look for an exact point satisfying every
                    # stated condition (premises, restrictions, domains, the active case) where the sides differ.
                    search = _counterexample(lhs, rhs, scope.facts + step.local, all_restrictions, scope.integers,
                                             scope.opaque | scope.root_opaque | step.opaque | claim_unsupported,
                                             required=claim_domain, always=trusted_facts,
                                             always_restrictions=trusted_restrictions)
                    check.search = search.record()
                    if search.outcome == "found":
                        self._witnessed(check, search)
                    else:
                        reasons.append({"incomplete": "constraints not fully read", "none": "no counterexample found",
                                        "limit": "counterexample search limit"}[search.outcome])
                check.reportable = not reasons
                check.why_not_reported = ", ".join(reasons) or None
            # A FACT-DEPENDENT refutation (stated values, a constant remainder modulo the facts, the values the facts
            # fix, the problem equation's solutions) may become a note only with an exact WITNESS: a full point
            # where every applicable condition holds (all trusted facts and restrictions, the premises it used, the
            # claim's written domain, integer domains) and the two sides are finite reals that differ. The decision's
            # own points are tried first. None found within the bounds: inconclusive, the note is suppressed (that
            # proves neither the claim nor that the assumptions are inconsistent). A CONDITIONAL refutation (it used
            # the solution's unverified statements) meets exactly the same standard, unread conditions included
            # (2026-12-01: "|x| = 2" is unread, so x = -1 from the solution's "x² = 1" may not be called a point
            # where every condition holds). When it fails, its internal contradiction stays in the diagnostics only,
            # labelled as not validated against the problem's conditions; it stays conditional, never trusted.
            if check.reportable and check.outcome == "refuted" and decision.facts and decision.detail != "numbers":
                represented = {s.name for f in decision.facts if f.source == "equation" for s in f.poly.free_symbols}
                witness = _counterexample(lhs, rhs, scope.facts + step.local, all_restrictions, scope.integers,
                                          scope.opaque | (scope.root_opaque - represented) | step.opaque
                                          | claim_unsupported, required=claim_domain,
                                          always=trusted_facts + list(decision.facts),
                                          always_restrictions=trusted_restrictions, seeds=decision.seeds)
                check.search = {**witness.record(), "purpose": "witness for a fact-dependent refutation"}
                if witness.outcome == "found":
                    check.witness = {_shown(k): _value_tex(v) for k, v in
                                     sorted(witness.point.items(), key=lambda i: str(i[0]))}
                    check.at_witness = [_value_tex(witness.left), _value_tex(witness.right)]
                else:
                    check.outcome, check.certified, check.reportable = "inconclusive", False, False
                    check.why_not_reported = f"no verified witness ({witness.outcome}: {witness.detail})"
                    check.detail += "; not reported: no verified witness"
                    # The decision's own point (if any) was NOT validated against every applicable condition: it is
                    # kept apart, never presented as a witness.
                    if check.witness:
                        check.search["unvalidated_point"] = check.witness
                        check.search["unvalidated_sides"] = check.at_witness
                    check.witness, check.at_witness = {}, None
                    if check.conditional:
                        check.search["observation"] = (
                            "internal contradiction with the solution's own unproved statements (conditional): "
                            "NOT validated against every applicable problem condition; not reported")
            # An asserted equality that is not an identity, not reported and not refuted is a stated FACT for what
            # follows, tagged as an unverified ASSERTION (a change of variable: a substitution): whatever is decided
            # with it is only conditional.
            if check.outcome in ("inconclusive", "not_identity") and not check.reportable and asserted and \
                    not flags["alternatives"] and not chain.alternatives and kind != "numeric":
                # The value of a letter, or of a defined quantity of free variables ("P = 8" at a minimum), holds only
                # where it is stated: a fact inside this step only.
                named_value = bool(lhs_defs or rhs_defs) and kind == "value"
                into = step.local if step.local or assignment or named_value else scope.facts
                source = "substitution" if flags["defining"] else "assertion"
                self._add_fact(lhs, rhs, scope, into, where.text(), source, guards=lhs_guards + rhs_guards,
                               restrict_into=step.local_restrictions if into is step.local else None)
            check.chain = {**context, "link": k + 1}
            own.append(check)
            self.analysis.checks.append(check)
            yield check
        # Endpoints of a chain of three or more members with a reportable link: assessed separately, after the whole
        # solution was read (`_events`), with the conditions in force HERE.
        if len(members) - start > 2 and any(c.reportable for c in own):
            all_restrictions = scope.restrictions + step.local_restrictions + step.sentence_restrictions
            chain_domain, chain_unsupported = _guard_restrictions(chain_guards, where.text(), "claim")
            self.jobs.append(_EndpointJob(
                context["id"], own, parsed[start], parsed[-1], where.text(), facts_before, list(all_restrictions),
                trusted_before,
                [r for r in all_restrictions if r.source in TRUSTED_SOURCES], set(scope.integers),
                frozenset(scope.trusted_integers), set(scope.opaque | step.opaque), set(scope.root_opaque),
                chain_domain, chain_unsupported, scope.equations, step.moduli))

    def assess_endpoints(self, job: _EndpointJob) -> dict[str, Any]:
        """The chain's FIRST = LAST, decided separately with the existing exact machinery and the conditions in force
        where the chain was written. Statuses:
          - "equal": proved exactly — an identity (wherever both are defined), the same number, or a zero remainder
            modulo TRUSTED stated conditions only (the problem's hypotheses, the active case, a substitution);
          - "conditional": equal only if equalities the solution itself asserted (unverified) hold — never confirmed;
          - "unequal": a certificate as strong as a reported link's — different numbers, a constant difference with no
            condition used, or a verified exact WITNESS satisfying every applicable condition (only at that point);
          - "unknown": anything else (no proof and no valid witness, a bound, unread conditions or members, "=" that
            may mean "≡"). Equality is never inferred from points; a failed link never decides the endpoints."""
        if job.first is None or job.last is None:
            return {"status": "unknown", "basis": "not read", "detail": "an endpoint was not read exactly"}
        (lhs, _, lhs_guards), (rhs, _, rhs_guards) = job.first, job.last
        own_domain, _ = _guard_restrictions(lhs_guards + rhs_guards, job.where, "claim")
        out: dict[str, Any] = {"domain": [r.shown for r in own_domain]}
        self.decider.domain = ([r for r in job.restrictions + job.chain_domain if r.source in TRUSTED_SOURCES],
                               job.trusted_integers)
        decision = self.decider.decide(lhs, rhs, job.facts, job.equations)
        premises = [{"shown": f.shown, "source": f.source, "trusted": f.source != "assertion"}
                    for f in decision.facts[:MAX_FACTS]]
        if decision.outcome == "confirmed":
            if not decision.facts:
                return {**out, "status": "equal", "basis": decision.detail, "detail": decision.detail}
            if any(f.source == "assertion" for f in decision.facts):
                return {**out, "status": "conditional", "basis": decision.detail, "premises": premises,
                        "detail": "equal only if the solution's unverified statements hold"}
            return {**out, "status": "equal", "basis": "given trusted conditions", "premises": premises,
                    "detail": decision.detail}
        if job.moduli and decision.outcome in ("refuted", "not_identity"):
            return {**out, "status": "unknown", "basis": "modular solution",
                    "detail": "\"=\" may stand for \"≡\" in a solution with a modulus"}
        if decision.outcome == "refuted" and decision.certified and not decision.facts and \
                decision.detail in ("numbers", "constant difference"):
            left, right = decision.left_value, decision.right_value
            if decision.detail == "numbers" and left is not None and right is not None and \
                    not (left.free_symbols or right.free_symbols):
                return {**out, "status": "unequal", "basis": "numbers", "left": _short_value(left),
                        "right": _short_value(right), "detail": decision.detail}
            # "x^2 - 1 = x^2 + 1": letters that cancel in the difference — a constant difference, not two numbers
            difference = decision.difference if decision.difference is not None else sp.radsimp(sp.expand(lhs - rhs))
            return {**out, "status": "unequal", "basis": "constant difference",
                    "difference": _latex(difference, {s: _shown(s) for s in difference.free_symbols}),
                    "detail": decision.detail}
        if decision.outcome in ("refuted", "not_identity"):
            if decision.outcome == "refuted":
                represented = {s.name for f in decision.facts if f.source == "equation" for s in f.poly.free_symbols}
                search = _counterexample(lhs, rhs, job.facts, job.restrictions, job.integers,
                                         job.opaque | (job.root_opaque - represented) | job.chain_unsupported,
                                         required=job.chain_domain, always=job.trusted_facts + list(decision.facts),
                                         always_restrictions=job.trusted_restrictions, seeds=decision.seeds)
            else:
                search = _counterexample(lhs, rhs, job.facts, job.restrictions, job.integers,
                                         job.opaque | job.root_opaque | job.chain_unsupported,
                                         required=job.chain_domain, always=job.trusted_facts,
                                         always_restrictions=job.trusted_restrictions)
            if search.outcome == "found":
                return {**out, "status": "unequal", "basis": "witness",
                        "witness": {_shown(k): _value_tex(v) for k, v in
                                    sorted(search.point.items(), key=lambda i: str(i[0]))},
                        "at_witness": [_value_tex(search.left), _value_tex(search.right)],
                        "premises": [{"shown": f.shown, "source": f.source, "trusted": f.source != "assertion"}
                                     for f in search.premises],
                        # the point also satisfies these unproved statements of the solution: said in the note
                        "assertions": [f.shown for f in search.premises if f.source == "assertion"],
                        "conditions": [re.sub(r" \[[a-z]+\]$", "", r) for r in search.record()["restrictions"]],
                        "detail": "verified exact witness: every applicable condition holds and the endpoints differ"}
            return {**out, "status": "unknown", "basis": f"no valid witness ({search.outcome})",
                    "detail": f"{decision.detail}; witness search {search.outcome}: {search.detail}"}
        return {**out, "status": "unknown", "basis": "not decided", "detail": decision.detail}

    @staticmethod
    def _witnessed(check: LinkCheck, search: _Search) -> None:
        """A verified counterexample. With stated conditions (premises, restrictions, domains) it refutes the
        transformation under those conditions — it satisfies them all, and also every earlier equality the solution
        asserted about these letters, so it does not depend on whether those are true. Without any condition it is the
        unconstrained "not an identity" finding. Either way it says nothing about the final answer."""
        def tex(value: Any) -> str:
            shown = _latex(value, {})
            if value.is_number and not value.is_Rational:
                shown += f" \\approx {sp.N(value, 6)}"
            return shown

        check.witness = {_shown(k): tex(v) for k, v in sorted(search.point.items(), key=lambda i: str(i[0]))}
        check.at_witness = [tex(search.left), tex(search.right)]
        check.left_value, check.right_value = tex(search.left), tex(search.right)
        check.premises = [{"shown": f.shown, "source": f.source, "trusted": f.source != "assertion"}
                          for f in search.premises]
        check.conditional = False
        if search.premises or search.restrictions:
            check.outcome, check.certified = "refuted", True
            check.detail = "counterexample satisfying every stated condition"

    @staticmethod
    def _record(where: _Where, left_tex: str, right_tex: str, kind: str, decision: _Decision,
                definitions: list[str]) -> LinkCheck:
        def latex(value: Any) -> str | None:
            if value is None:
                return None
            shown = _latex(value, {s: _shown(s) for s in value.free_symbols})
            if value.is_number and value.is_real and not value.is_Rational:  # 6^{3/4}: also give a decimal value
                shown += f" \\approx {sp.N(value, 4)}"
            return shown

        return LinkCheck(
            where.part, where.step, f"{left_tex.strip()} = {right_tex.strip()}", kind, decision.outcome,
            decision.certified, False, decision.detail, difference=latex(decision.difference),
            left_value=latex(decision.left_value), right_value=latex(decision.right_value),
            witness={_shown(k): str(latex(v)) for k, v in sorted(decision.witness.items(), key=lambda i: str(i[0]))},
            at_witness=[str(latex(v)) for v in decision.at_witness] if decision.at_witness else None,
            facts=[f.shown for f in decision.facts[:3]], definitions=list(dict.fromkeys(definitions)))


def _value_tex(value: Any) -> str:
    """An exact value in LaTeX, with a decimal approximation when it is not rational (√2 ≈ 1.414)."""
    shown = _latex(value, {})
    if value.is_number and not value.is_Rational:
        shown += f" \\approx {sp.N(value, 6)}"
    return shown


def _short_value(value: Any) -> str:
    """A number for an endpoint note: its exact form when short after rationalising, else only its decimal value (the
    inequality itself was decided exactly)."""
    try:
        simple = sp.radsimp(value)
    except (TypeError, ValueError, ArithmeticError):
        simple = value
    shown = _value_tex(simple)
    return shown if len(shown) <= 60 else f"\\approx {sp.N(value, 6)}"


def _shown(symbol: Any) -> str:
    """LaTeX of a symbol as the solution writes it (t with v = t² is shown as √v)."""
    name = symbol.name
    return f"\\sqrt{{{_display(name[1:])}}}" if name.startswith("T") else _display(name)


def _events(problem: str, solution: ModelSolution, analysis: Analysis) -> Iterator[tuple[str, Any]]:
    """("check", LinkCheck) for every link, exactly as before; then ("links_done", None); then, for the chains of three
    or more members that still have a reportable link (in note order, at most MAX_ENDPOINT_CHAINS, within
    ENDPOINT_BUDGET_SECONDS), ("endpoints", (chain id, assessment)), the assessment also set on the chain's checks.
    The endpoint phase starts only after every link was read: it can never delay, drop or change a link check."""
    reader = _Reader(analysis)
    try:
        base = reader.problem(problem)
    except Exception as exc:  # a checker bug must not abort the solve
        analysis.skip(f"checker error: {type(exc).__name__}")
        base = _Scope()
    for part in solution.parts:
        try:
            for check in reader.part(part.label, list(part.steps), part.final_answer_latex, base):
                yield "check", check
        except Exception as exc:  # counted, never confirmed
            analysis.skip(f"checker error: {type(exc).__name__}")
    yield "links_done", None
    jobs = [j for j in reader.jobs if any(c.reportable for c in j.checks)]
    jobs.sort(key=lambda j: min((not c.certified, c.part, c.step if c.step is not None else 10**6)
                                for c in j.checks if c.reportable))
    if not jobs:
        return
    analysis.endpoint_status = "complete"
    started = time.monotonic()
    for n, job in enumerate(jobs):
        if n >= MAX_ENDPOINT_CHAINS or time.monotonic() - started > ENDPOINT_BUDGET_SECONDS:
            assessment = {"status": "not_checked",
                          "why": "endpoint chain limit" if n >= MAX_ENDPOINT_CHAINS else "endpoint time budget"}
            analysis.endpoint_status = "budget"
        else:
            try:
                assessment = reader.assess_endpoints(job)
            except Exception as exc:  # never a confirmation
                assessment = {"status": "unknown", "basis": "checker error", "detail": type(exc).__name__}
        for check in job.checks:
            check.chain = {**(check.chain or {}), "endpoints": assessment}
        analysis.endpoint_seconds = round(time.monotonic() - started, 4)
        yield "endpoints", (job.id, assessment)


def iter_analysis(problem: str, solution: ModelSolution, analysis: Analysis | None = None) -> Iterator[LinkCheck]:
    """Read the problem (definitions, hypotheses) and every part; yield each completed link check. An unexpected
    failure on one part is counted ("checker error: …") and never becomes a confirmed claim. When the iteration is
    exhausted, the chains' endpoint assessments have been set on their checks."""
    analysis = analysis if analysis is not None else Analysis()
    for kind, value in _events(problem, solution, analysis):
        if kind == "check":
            yield value


def analyse(problem: str, solution: ModelSolution) -> Analysis:
    """In-process analysis without a wall-clock bound (tests, offline scripts). The app uses `analyse_bounded`."""
    analysis = Analysis()
    for _ in iter_analysis(problem, solution, analysis):
        pass
    return analysis


# --- bounded execution (the app's only entry point) -------------------------------------------------------------------

DEADLINE_SECONDS = 4.0


def stream_analysis(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Runs in the sandbox child (app/tools/sandbox.py STREAMS): each completed check as soon as it is known."""
    solution = ModelSolution.model_validate(payload["solution"])
    analysis = Analysis()
    for kind, value in _events(str(payload.get("problem", "")), solution, analysis):
        if kind == "check":
            yield {"check": asdict(value), "unsupported": dict(analysis.unsupported)}
        elif kind == "links_done":  # every link was read: the analysis is complete whatever follows
            yield {"final": True, "unsupported": dict(analysis.unsupported)}
        else:
            yield {"endpoints": {"id": value[0], "assessment": value[1]}}
    yield {"endpoints_final": True, "endpoint_status": analysis.endpoint_status,
           "endpoint_seconds": analysis.endpoint_seconds}


async def analyse_bounded(problem: str, solution: ModelSolution, deadline_seconds: float | None = None) -> Analysis:
    """The whole analysis in a killable child process under one deadline. Never raises for checker problems: a
    timeout or failure gives status "timeout"/"error" with the checks completed before it."""
    from ..tools import sandbox  # local: the child process imports this module

    deadline = DEADLINE_SECONDS if deadline_seconds is None else deadline_seconds
    outcome = await sandbox.run_stream("equality_analysis",
                                       {"problem": problem, "solution": solution.model_dump(mode="json")}, deadline)
    analysis = Analysis(seconds=outcome.seconds)
    final = endpoints_final = False
    assessments: dict[str, dict[str, Any]] = {}
    for item in outcome.items:
        if "check" in item:
            analysis.checks.append(LinkCheck(**item["check"]))
        elif "endpoints" in item:
            assessments[item["endpoints"]["id"]] = item["endpoints"]["assessment"]
        elif item.get("endpoints_final"):
            endpoints_final = True
            analysis.endpoint_status = str(item.get("endpoint_status", ""))
            analysis.endpoint_seconds = item.get("endpoint_seconds")
        if "unsupported" in item:
            analysis.unsupported = dict(item["unsupported"])
        final = final or bool(item.get("final"))
    for check in analysis.checks:
        if check.chain is not None and check.chain.get("id") in assessments:
            check.chain["endpoints"] = assessments[check.chain["id"]]
    # Every link was read once "final" arrived: a deadline or failure AFTER it can only cut the endpoint phase (the
    # links' status is unchanged; unassessed endpoints stay "not_checked").
    if final:
        analysis.status = "complete"
        if not endpoints_final:
            analysis.endpoint_status = outcome.status if outcome.status != "complete" else "error"
            for check in analysis.checks:
                if check.chain is not None and check.reportable and \
                        check.chain.get("endpoints", {}).get("status") == "not_checked":
                    check.chain["endpoints"] = {"status": "not_checked",
                                                "why": f"endpoint phase cut off ({analysis.endpoint_status})"}
    elif outcome.status == "timeout":
        analysis.status, analysis.detail = "timeout", outcome.error or "deadline"
    else:
        analysis.status, analysis.detail = "error", outcome.error or "no final report from the checker"
    return analysis


# --- notes for the examiner -------------------------------------------------------------------------------------------

INCOMPLETE_NOTE = ("Công cụ kiểm tra đẳng thức đã dừng trước khi đọc hết lời giải ({why}): các đẳng thức còn lại CHƯA "
                   "được kiểm tra, không được coi là đúng.")


def _where_text(check: LinkCheck) -> str:
    return _Where(check.part, check.step).text().capitalize()


def _note(check: LinkCheck) -> str:
    where, claim = _where_text(check), f"${check.claim}$"
    sides = (f"vế trái $= {check.left_value}$, vế phải $= {check.right_value}$"
             if check.left_value is not None and check.right_value is not None else None)
    point = ", ".join(f"${k} = {v}$" for k, v in check.witness.items())
    at_point = (f"tại {point}: vế trái $= {check.at_witness[0]}$, vế phải $= {check.at_witness[1]}$"
                if point and check.at_witness else None)
    given = []
    if check.definitions:
        given.append(f"theo định nghĩa {', '.join(check.definitions)}")
    # a fact-dependent refutation cites its verified witness: ONE exact example, never an exhaustive check
    witnessed = (check.search or {}).get("purpose") == "witness for a fact-dependent refutation" and at_point
    example = (f" Ví dụ đã kiểm tra chính xác (mọi điều kiện đã nêu đều thỏa mãn): {at_point}." if witnessed else "")
    if check.outcome == "refuted" and check.kind == "numeric":
        return f"{where}: đẳng thức {claim} là SAI — tính chính xác: {sides}."
    if check.outcome == "refuted" and check.detail.startswith("counterexample"):
        conditions = [p["shown"] for p in check.premises if p["source"] != "assertion"] + \
            [r for r in (check.search or {}).get("restrictions", [])]
        conditions = [f"định nghĩa {d}" for d in check.definitions] + \
            [re.sub(r" \[[a-z]+\]$", "", c) for c in conditions]
        conditions = conditions[:5]
        satisfied = f" (thỏa mãn {', '.join(conditions)})" if conditions else ""
        return (f"{where}: phép biến đổi {claim} không đúng với mọi giá trị thỏa mãn điều kiện đã cho: tại {point}"
                f"{satisfied} thì vế trái $= {check.at_witness[0]}$, vế phải $= {check.at_witness[1]}$"
                f" (kiểm tra chính xác). Phản ví dụ này chỉ cho thấy bước biến đổi sai, không cho biết đáp số đúng "
                f"hay sai." if check.at_witness else f"{where}: phép biến đổi {claim} không đúng với mọi giá trị "
                f"thỏa mãn điều kiện đã cho, chẳng hạn tại {point}{satisfied}.")
    if check.outcome == "refuted" and check.conditional:
        unverified = [p["shown"] for p in check.premises if p["source"] == "assertion"]
        trusted = [p["shown"] for p in check.premises if p["source"] != "assertion"]
        if check.definitions:
            trusted = [f"định nghĩa {d}" for d in check.definitions] + trusted
        reason = sides or at_point or f"hiệu hai vế bằng ${check.difference}$, khác 0"
        return (f"{where}: đẳng thức {claim} mâu thuẫn với các đẳng thức chính lời giải đã viết "
                f"({', '.join(unverified)}; công cụ chưa tự kiểm tra các đẳng thức này)"
                f"{': cùng với ' + ', '.join(trusted) if trusted else ''} thì {reason}. Nếu các đẳng thức đó đúng "
                f"thì bước này sai.{example}")
    if check.outcome == "refuted" and check.detail.startswith("not an identity, and false at every solution"):
        return (f"{where}: {claim} là SAI: đây không phải hằng đẳng thức (hiệu hai vế bằng ${check.difference}$) và "
                f"cũng không đúng tại nghiệm nào của {', '.join(check.facts)}; chẳng hạn {at_point or sides}."
                f"{example if witnessed and not at_point else ''}")
    if check.outcome == "refuted":
        if check.facts:
            given.append(f"với {', '.join(check.facts)}")
        reason = sides or at_point or f"hiệu hai vế bằng ${check.difference}$, khác 0"
        return f"{where}: đẳng thức {claim} là SAI: {' và '.join(given) + ' thì ' if given else ''}{reason}.{example}"
    used = f" (kể cả khi dùng {', '.join(check.facts)})" if check.facts else ""
    return (f"{where}: {claim} không phải là hằng đẳng thức{' (' + given[0] + ')' if given else ''}: hiệu hai vế "
            f"bằng ${check.difference}$, khác 0{used}; chẳng hạn tại {point}: {sides}. Công cụ không thấy giả thiết "
            "nào khác ràng buộc các biến này; nếu lời giải không dùng giả thiết như vậy thì bước này sai.")


_STEP_ONLY = " Phản ví dụ này chỉ cho thấy bước biến đổi sai, không cho biết đáp số đúng hay sai."
_UNKNOWN_WHY = {"not read": " (có biểu thức không đọc được chính xác)",
                "modular solution": " (lời giải có đồng dư: dấu \"=\" có thể mang nghĩa \"≡\")",
                "no valid witness (incomplete)": " (có điều kiện của các chữ này mà công cụ chưa đọc được)",
                "no valid witness (limit)": " (vượt giới hạn tìm kiếm)",
                "no valid witness (none)": " (không tìm thấy trong phạm vi tìm kiếm có giới hạn)"}


def _endpoint_text(endpoints: dict[str, Any]) -> str:
    """The SEPARATE assessment of a chain's first = last, worded by what was actually established."""
    status, basis = endpoints.get("status"), endpoints.get("basis", "")
    premises = endpoints.get("premises") or []
    if status == "equal":
        if basis == "given trusted conditions":
            return (f"ĐÚNG khi dùng {', '.join(p['shown'] for p in premises)} — kiểm tra chính xác, chỉ dùng điều "
                    "kiện đã cho, không dùng các mắt nối của chuỗi")
        if basis == "numbers":
            return "ĐÚNG — kiểm tra chính xác: hai đầu chuỗi là cùng một số"
        domain = endpoints.get("domain") or []
        return ("ĐÚNG — kiểm tra chính xác: hai biểu thức bằng nhau với mọi giá trị làm chúng xác định"
                + (f" ({', '.join(domain)})" if domain else ""))
    if status == "conditional":
        unverified = [p["shown"] for p in premises if not p["trusted"]]
        return ("CHƯA được xác nhận — hai đầu chuỗi chỉ bằng nhau nếu các đẳng thức lời giải tự viết là đúng "
                f"({', '.join(unverified)}; công cụ chưa kiểm tra các đẳng thức này)")
    if status == "unequal":
        if basis == "witness":
            point = ", ".join(f"${k} = {v}$" for k, v in endpoints["witness"].items())
            left, right = endpoints["at_witness"]
            also = endpoints.get("assertions") or []
            holds = ("mọi điều kiện đã nêu đều thỏa mãn tại đó" if not also else "mọi điều kiện đã nêu, kể cả các "
                     f"đẳng thức lời giải tự viết ({', '.join(also)}), đều thỏa mãn tại đó")
            return (f"KHÔNG bằng nhau tại {point} ({holds}): đầu chuỗi $= {left}$, "
                    f"cuối chuỗi $= {right}$ (kiểm tra chính xác; chỉ khẳng định tại điểm này)")
        if basis == "numbers":
            return f"SAI — tính chính xác: đầu chuỗi $= {endpoints['left']}$, cuối chuỗi $= {endpoints['right']}$"
        return f"SAI — kiểm tra chính xác: hiệu hai đầu chuỗi luôn bằng ${endpoints['difference']}$, khác 0"
    if status == "unknown":
        return ("CHƯA xác định — công cụ không chứng minh được hai đầu chuỗi bằng nhau, cũng không tìm được phản ví "
                f"dụ hợp lệ{_UNKNOWN_WHY.get(basis, '')}; không được coi là đúng hay sai")
    return "chưa được công cụ đánh giá (giới hạn thời gian hoặc số chuỗi); không được coi là đúng hay sai"


def _display_member(member: str) -> str:
    """A member as written, without the sentence's trailing period or comma (kept as written in the record)."""
    return re.sub(r"\s*[.,;]\s*$", "", member)


def _chain_scope(chain: dict[str, Any], first_note_of_chain: bool) -> str:
    """Which link of which written chain a note is about, and what it does NOT establish. Empty for a two-member
    chain, whose single link is the endpoint comparison itself."""
    endpoints = chain.get("endpoints") or {}
    if endpoints.get("status") in (None, "this_link"):
        return ""
    k, n = chain["link"], chain["links"]
    if not first_note_of_chain:
        return (f" Phạm vi: chỉ nói về mắt nối thứ {k}/{n} của cùng chuỗi đẳng thức ở ghi chú trên (xem đánh giá "
                "riêng về hai đầu chuỗi ở đó); không tự cho thấy hai đầu chuỗi khác nhau, không cho biết đáp số đúng "
                "hay sai.")
    members = [_display_member(m) for m in chain["members"]]
    first, last = _display_member(chain["first"]), _display_member(chain["last"])
    full = len(members) == chain["member_count"] <= 5 and sum(len(m) for m in members) <= 160
    shown = " = ".join(members) if full else f"{first} = \\dots = {last}"
    which = f"thứ {chain['index']}/{chain['chains_in_step']} của bước này " \
        if chain.get("chains_in_step", 1) > 1 else ""
    return (f" Phạm vi: nhận xét này chỉ nói về mắt nối thứ {k}/{n} (biểu thức thứ {k} và thứ {k + 1}) của chuỗi đẳng "
            f"thức {which}${shown}$; mọi giá trị nêu trên chỉ áp dụng cho hai biểu thức đó. Riêng nhận xét này không "
            "cho thấy hai đầu chuỗi khác nhau và không cho biết đáp số đúng hay sai. Hai đầu chuỗi "
            f"${first} = {last}$ được đánh giá riêng: {_endpoint_text(endpoints)}.")


def examiner_notes(analysis: Analysis) -> list[str]:
    """Notes for the examiner: certain refutations first, then reported non-identities; when the analysis did not
    finish, a note saying so (its silence is not "nothing false"). Never a verdict on the solution. A link of a
    written chain of three or more members carries its scope: which link, that it alone shows neither different
    endpoints nor a wrong answer, and the separate endpoint assessment (once per chain)."""
    reported = [c for c in analysis.checks if c.reportable]
    reported.sort(key=lambda c: (not c.certified, c.part, c.step if c.step is not None else 10**6))
    notes: list[str] = []
    seen: set[str] = set()
    described: set[str] = set()
    for check in reported:
        if check.claim in seen:
            continue
        seen.add(check.claim)
        note = _note(check)
        scope = _chain_scope(check.chain, check.chain["id"] not in described) if check.chain else ""
        if scope:
            described.add(check.chain["id"])  # type: ignore[index]
            note = note.replace(_STEP_ONLY, "") + scope
        notes.append(note)
    if analysis.status != "complete":
        why = "quá thời gian" if analysis.status == "timeout" else "lỗi của công cụ"
        return [*notes[:MAX_NOTES - 1], INCOMPLETE_NOTE.format(why=why)]
    return notes[:MAX_NOTES]
