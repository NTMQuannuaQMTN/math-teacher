"""Deliberately misbehaving stream targets for the deadline tests (imported in the sandbox CHILD process only).

Not collected by pytest (no test_ prefix). Each is selected in a test by pointing
`app.tools.sandbox.STREAMS["modular_analysis"]` at it.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from app.verification.modular_claims import stream_analysis


def refute_then_spin(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """The real analysis up to its first completed check, then CPU-bound work that never ends."""
    for item in stream_analysis(payload):
        yield item
        if "check" in item:
            break
    n = 0
    while True:  # busy, not sleeping: only killing the process stops it
        n += 1


def spin(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    n = 0
    while True:
        n += 1
        if n < 0:  # pragma: no cover — makes this a generator
            yield {}


def crash(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    yield from ()
    raise ZeroDivisionError("integer modulo by zero")

