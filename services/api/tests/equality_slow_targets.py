"""Deliberately misbehaving stream targets for the equality-checker deadline tests (imported in the sandbox CHILD).

Not collected by pytest (no test_ prefix). A test selects one by pointing
`app.tools.sandbox.STREAMS["equality_analysis"]` at it.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from app.verification.equality_claims import stream_analysis


def refute_then_spin(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The real analysis up to its first completed check, then CPU-bound work that never ends."""
    for item in stream_analysis(payload):
        yield item
        if "check" in item:
            break
    n = 0
    while True:  # busy, not sleeping: only killing the process stops it
        n += 1


def counterexample_then_spin(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The real analysis up to its first verified counterexample, then CPU-bound work that never ends."""
    for item in stream_analysis(payload):
        yield item
        if "check" in item and item["check"].get("search") and item["check"]["search"]["outcome"] == "found":
            break
    n = 0
    while True:
        n += 1
