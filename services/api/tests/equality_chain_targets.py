"""A stream target for the chain-context tests (imported in the sandbox CHILD; not collected by pytest).

`links_then_spin`: the real analysis through its "final" item (every link read), then CPU-bound work that never ends
— the deadline falls inside the endpoint phase.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from app.verification.equality_claims import stream_analysis


def links_then_spin(payload: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for item in stream_analysis(payload):
        yield item
        if item.get("final"):
            break
    n = 0
    while True:  # busy, not sleeping: only killing the process stops it
        n += 1
