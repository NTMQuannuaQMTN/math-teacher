"""EXPERIMENTAL examiner rubric candidates. Nothing in the app imports this module: the app always uses
`critic.CRITIC_SYSTEM` (baseline A). Only the guarded, examiner-only calibration runner
(scripts/examiner_calibration.py) passes a candidate to `critique_solution(..., system=...)`.

Candidate B (frozen 2026-11-30, before any live call) is baseline A plus exactly the edits in `RUBRIC_B_EDITS`, each
replacing one unique span of A. Output schema, model routing, sampling, token limit, retries and acceptance are not
touched; only the system text differs.

Why each edit (docs/math-agent/math-teacher-examiner-calibration-report.md, §2):
1. The gap list says "a fact outside the Grade 9 programme used without proof"; the curriculum policy marks Fermat's
   little theorem as only `discouraged` (a warning that never blocks), and the official Hải Phòng 2025 key cites
   Fermat and Wilson without proof. The gap item now points to the named-theorem rule instead of covering them.
2. A named-theorem rule (cite without proof, but check hypotheses and application; never covers a non-standard
   claim or the question's own result) and an answer-versus-derivation rule (an invalid step does not make the final
   answer wrong; claim that only with a check; report inconsistencies without picking a side; no unverified
   replacement answer).
3. "Exactly why" now names the false assertion or missing inference, and every statement in the examiner's own
   explanation must itself be true.
"""

from __future__ import annotations

import hashlib

from .critic import CRITIC_SYSTEM

RUBRIC_B_EDITS: tuple[tuple[str, str], ...] = (
    (
        "a fact outside the Grade 9 programme used without proof), a missing",
        "a fact outside the Grade 9 programme used without proof, except a named theorem as below), a missing",
    ),
    (
        "deriving a ≡ b from a^k ≡ b^k.\n",
        "deriving a ≡ b from a^k ≡ b^k.\n"
        "A theorem cited by name needs no proof when it is in the programme (Vi-ét, Cô-si, Bunhiacopxki, Ta-lét,\n"
        "Py-ta-go, …) or official keys cite it without proof (Fermat nhỏ, Wilson): check instead that its hypotheses\n"
        "hold and that it is applied correctly; used outside its hypotheses or with a wrong conclusion it is an "
        "\"error\".\n"
        "This never covers a specific claim that is not a named theorem, nor the result the question asks to "
        "establish.\n"
        "An invalid step does not make the final answer wrong. Call the final answer wrong only when you show it: a\n"
        "direct calculation, a substitution that fails, a counterexample, a tool note, or a complete argument. "
        "When the\n"
        "steps and the final answer disagree, report the inconsistency; call one side correct only if you checked it\n"
        "that way. If the value cannot be settled, say that it is not established; never give a replacement "
        "answer you\n"
        "have not verified.\n",
    ),
    (
        "do not report a step as wrong\nunless you can say exactly why;",
        "do not report a step as wrong\nunless you can say exactly why, naming the false assertion or the missing "
        "inference; every mathematical\nstatement in your own explanation must itself be true: check each one "
        "and leave "
        "out a remark you are not\nsure of;",
    ),
)


def _apply(base: str, edits: tuple[tuple[str, str], ...]) -> str:
    text = base
    for old, new in edits:
        if text.count(old) != 1:
            raise ValueError(f"rubric edit anchor must occur exactly once: {old[:50]!r}")
        text = text.replace(old, new)
    return text


CRITIC_SYSTEM_B = _apply(CRITIC_SYSTEM, RUBRIC_B_EDITS)

RUBRICS: dict[str, str] = {"A": CRITIC_SYSTEM, "B": CRITIC_SYSTEM_B}


def rubric_sha256(name: str) -> str:
    return hashlib.sha256(RUBRICS[name].encode("utf-8")).hexdigest()
