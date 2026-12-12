"""Conservative math-source coverage for OPTIONAL overview and hints.

This is not a truth prover or a natural-language entailment checker. A formula not found in the
reviewed proof is unsupported, not necessarily false. Omit optional unsupported text rather than
inventing a repair. Never change proof steps, findings, verification or acceptance.
"""
from __future__ import annotations

import re
from typing import Any

_MATH = re.compile(r"(?<!\\)\$\$(.*?)\$\$|(?<!\\)\$(?!\$)(.*?)(?<!\\)\$|\\\((.*?)\\\)|\\\[(.*?)\\\]", re.S)
_LEFTOVER = re.compile(r"(?<!\\)\$|\\[([]|\\(?:sqrt|frac|dfrac|tfrac)\b|[=<>≤≥≠^]|sqrt\(")
_TOKEN = re.compile(r"\\[A-Za-z]+|[A-Za-z]+|\d+(?:[.,]\d+)?|[^\s]")
_SEPARATOR = "\x00"
MAX_SOURCE_CHARS = 250_000


def _fragments(text: str) -> tuple[list[str], bool]:
    fragments = [next(group for group in match.groups() if group is not None) for match in _MATH.finditer(text)]
    leftover = _MATH.sub("", text)
    return fragments, not bool(_LEFTOVER.search(leftover))


def _tokens(text: str) -> str:
    text = re.sub(r"\\(?:left|right)(?![A-Za-z])", "", text)
    text = re.sub(r"\\[,;! ]", "", text)
    text = re.sub(r"\\(?:dfrac|tfrac)(?![A-Za-z])", r"\\frac", text)
    # Preserve braces and operator scope; do NOT cancel, reorder or guess algebraic equivalence.
    return _SEPARATOR + _SEPARATOR.join(_TOKEN.findall(text)) + _SEPARATOR


def proof_math_sources(solution: dict[str, Any]) -> tuple[str, ...]:
    chunks, total = [], 0
    for part in solution.get("parts") or []:
        if not isinstance(part, dict):
            continue
        for step in part.get("steps") or []:
            if not isinstance(step, str):
                continue
            total += len(step)
            if total > MAX_SOURCE_CHARS:
                return ()
            fragments, closed = _fragments(step)
            if closed:
                chunks.extend(_tokens(fragment) for fragment in fragments)
    return tuple(chunks)


def unsupported_math(text: str, sources: tuple[str, ...]) -> tuple[str, ...]:
    fragments, closed = _fragments(text)
    if not closed:
        return ("unclosed_math",)
    return tuple(fragment for fragment in fragments if not any(_tokens(fragment) in source for source in sources))


def covered_hints(hints: list[dict[str, Any]], sources: tuple[str, ...]) -> list[dict[str, Any]]:
    return [hint for hint in hints if isinstance(hint, dict)
            and isinstance(hint.get("text_vi"), str)
            and hint.get("level") in {"concept", "observation", "strategy", "key_step"}
            and not unsupported_math(hint["text_vi"], sources)]


def covered_presentation(
    solution: dict[str, Any], hints: list[dict[str, Any]],
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    sources = proof_math_sources(solution)
    overview = solution.get("approach_vi")
    if isinstance(overview, str) and unsupported_math(overview, sources):
        solution = {**solution, "approach_vi": ""}
    return solution, covered_hints(hints, sources)
