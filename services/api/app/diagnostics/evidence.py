"""Attempt-level evidence capture for diagnostic runs. OFF by default.

Every hook in the app (`span`, `annotate`, `emit`, `next_attempt`, …) is a no-op unless a diagnostic script has
activated a `Recorder` with `recording(...)` in the current context. Nothing here is ever read back by the app: hooks
return nothing that a caller decides on, and a recorder that fails to write disables itself instead of raising, so
capture on or off cannot change a solve.

Records are JSON lines, each with `run_id`, `id`, `parent_id`, `kind` and `event`:
  - `start` / `end` of a span (`end` carries `elapsed_ms`, `outcome` and everything annotated while it was open),
  - `point` for a single event (a transport retry, an edit result, ledger rows).
Spans nest: diagnostic_run > solve_run > solve_attempt > structured_call (or examiner > structured_call) >
format_round (round 0 = first reply, >0 = JSON repair) > provider_call (transport attempt 1, 2, …).

What is captured: the model's RETURNED content only, bounded (`capture_truncated` marks our own cut, separate from the
provider's `finish_reason == "length"`), with `<think>…</think>` blocks removed. Never captured: prompts (only their
size), hidden reasoning (the SoCLaaS adapter does not keep it), credentials, headers or settings secrets; any string
equal to a registered secret is replaced by "[REDACTED]".
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import logging
import os
import re
import time
import uuid
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

DEFAULT_MAX_TEXT_CHARS = 20_000
_THINK = re.compile(r"<think>.*?(?:</think>|\Z)", re.S | re.I)
# Keys that could hold hidden reasoning or credentials: dropped wherever they appear in a captured object.
_FORBIDDEN_KEYS = {"reasoning", "reasoning_content", "thinking_content", "chain_of_thought", "authorization",
                   "api_key", "soclaas_api_key", "headers", "cookie", "password", "token", "secret"}


class Recorder:
    """Appends evidence records to one local JSONL file (created 0600 in a 0700 directory)."""

    def __init__(self, path: Path, run_id: str, *, max_text_chars: int = DEFAULT_MAX_TEXT_CHARS,
                 secrets: Sequence[str] = ()) -> None:
        self.path = path
        self.run_id = run_id
        self.max_text_chars = max_text_chars
        self.secrets = [s for s in secrets if s and len(s) >= 6]
        self.failed = False
        self.error: str | None = None
        self.records_written = 0

    def write(self, record: dict[str, Any]) -> None:
        if self.failed:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            line = json.dumps({"run_id": self.run_id, **record}, ensure_ascii=False, default=str) + "\n"
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)
            self.records_written += 1
        except Exception as exc:  # capture must never break a solve
            self.fail(exc)

    def fail(self, exc: BaseException) -> None:
        self.failed = True
        self.error = f"{type(exc).__name__}: {str(exc)[:200]}"
        logger.warning("diagnostic_evidence_disabled", extra={"error_type": type(exc).__name__})


_RECORDER: ContextVar[Recorder | None] = ContextVar("diagnostic_recorder", default=None)
_CURRENT: ContextVar[Span | None] = ContextVar("diagnostic_span", default=None)
_ATTEMPTS: ContextVar[_AttemptSequence | None] = ContextVar("diagnostic_attempts", default=None)


def active() -> bool:
    recorder = _RECORDER.get()
    return recorder is not None and not recorder.failed


@contextmanager
def recording(recorder: Recorder) -> Iterator[Recorder]:
    """Activate capture for the code run inside this block (and the tasks it starts)."""
    token = _RECORDER.set(recorder)
    span_token = _CURRENT.set(None)
    try:
        yield recorder
    finally:
        _CURRENT.reset(span_token)
        _RECORDER.reset(token)


# --- value preparation (only ever called while a recorder is active) -------------------------------------------

def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _clean(value: Any, recorder: Recorder, depth: int = 0) -> Any:
    if callable(value) and not isinstance(value, type):
        value = value()
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    elif dataclasses.is_dataclass(value) and not isinstance(value, type):
        value = dataclasses.asdict(value)
    if isinstance(value, Decimal | uuid.UUID | datetime | date | Path):
        return str(value)
    if isinstance(value, str):
        return _clean_text(value, recorder)
    if depth > 12:
        return "[capture depth limit]"
    if isinstance(value, dict):
        return {str(k): _clean(v, recorder, depth + 1) for k, v in value.items()
                if str(k).lower() not in _FORBIDDEN_KEYS}
    if isinstance(value, list | tuple | set):
        return [_clean(v, recorder, depth + 1) for v in value]
    if value is None or isinstance(value, bool | int | float):
        return value
    return _clean_text(repr(value), recorder)


def _clean_text(text: str, recorder: Recorder) -> str:
    for secret in recorder.secrets:
        text = text.replace(secret, "[REDACTED]")
    text = _THINK.sub("[think block removed]", text)
    if len(text) > recorder.max_text_chars:
        text = text[:recorder.max_text_chars] + f" [capture truncated: {len(text)} chars in total]"
    return text


def captured_text(text: str | None) -> Callable[[], dict[str, Any]]:
    """Returned model content, bounded. Lazy: evaluated only while capturing."""
    def build() -> dict[str, Any]:
        recorder = _RECORDER.get()
        if text is None or recorder is None:
            return {"available": False}
        without_think = _THINK.sub("", text)
        limit = recorder.max_text_chars
        shown = without_think[:limit]
        for secret in recorder.secrets:
            shown = shown.replace(secret, "[REDACTED]")
        return {"available": True, "text": shown, "chars_total": len(without_think),
                "capture_truncated": len(without_think) > limit,
                "think_blocks_removed": len(_THINK.findall(text))}
    return build


def parse_errors(exc: BaseException) -> list[dict[str, Any]]:
    """Exact parse/schema errors, with field paths for schema errors."""
    if isinstance(exc, ValidationError):
        return [{"type": e.get("type"), "path": ".".join(str(p) for p in e.get("loc", ())), "message": e.get("msg")}
                for e in exc.errors(include_url=False, include_input=False)[:50]]
    if isinstance(exc, json.JSONDecodeError):
        return [{"type": "json_decode", "path": None, "message": exc.msg, "position": exc.pos, "line": exc.lineno,
                 "column": exc.colno}]
    return [{"type": type(exc).__name__, "path": None, "message": str(exc)[:500]}]


# SoCLaaS (vLLM) error text when a request asks for server-side structured output on an engine already locked to a
# different structured-output backend (seen 2026-11-28: "... only supports one backend per engine. The engine is
# already using 'guidance', but this request resolved to 'xgrammar' ...").
BACKEND_CONFLICT_MARKER = "only supports one backend per engine"


def failure_class(outcome: str | None, message: str | None) -> str | None:
    """Class of a failed provider call for diagnosis: `backend_conflict` for the structured-output engine conflict,
    otherwise the recorded outcome (provider_server_error, provider_timeout, …). None for a successful call."""
    if not outcome or not outcome.startswith("provider_"):
        return None
    if message and BACKEND_CONFLICT_MARKER in message:
        return "backend_conflict"
    return outcome


def failure_counts(path: Path) -> dict[str, int]:
    """Failed provider calls in an evidence file, by `failure_class`."""
    counts: dict[str, int] = {}
    if not path.exists():
        return counts
    for line in path.read_text(encoding="utf-8").splitlines():
        record = json.loads(line) if line.strip() else {}
        if record.get("kind") == "provider_call" and record.get("event") == "end":
            cls = failure_class(record.get("outcome"), record.get("provider_message"))
            if cls:
                counts[cls] = counts.get(cls, 0) + 1
    return counts


def digest(value: BaseModel | None) -> str | None:
    """Stable short id of a solution version, used to link an examiner or editor to the exact text it saw."""
    if value is None:
        return None
    return hashlib.sha256(value.model_dump_json().encode("utf-8")).hexdigest()[:16]


# --- spans ----------------------------------------------------------------------------------------------------

class Span:
    def __init__(self, recorder: Recorder, kind: str, parent: Span | None) -> None:
        self.recorder = recorder
        self.kind = kind
        self.parent = parent
        self.id = f"{kind}-{uuid.uuid4().hex[:10]}"
        self.started = time.monotonic()
        self.fields: dict[str, Any] = {}
        self.closed = False

    def set(self, **fields: Any) -> None:
        try:
            self.fields.update({k: _clean(v, self.recorder) for k, v in fields.items()})
        except Exception as exc:
            self.recorder.fail(exc)

    def close(self, error: BaseException | None = None) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            end: dict[str, Any] = {"event": "end", "id": self.id, "kind": self.kind, "at": _now(),
                                   "elapsed_ms": int((time.monotonic() - self.started) * 1000), **self.fields}
            if error is not None:
                end.setdefault("outcome", "exception")
                end["exception"] = {"type": type(error).__name__, "code": getattr(error, "code", None),
                                    "message": _clean_text(str(error)[:300], self.recorder)}
            self.recorder.write(end)
        except Exception as exc:
            self.recorder.fail(exc)


class _NullSpan:
    id = None

    def set(self, **fields: Any) -> None:
        return None


NULL = _NullSpan()


def _open(kind: str, fields: dict[str, Any]) -> Span | None:
    recorder = _RECORDER.get()
    if recorder is None or recorder.failed:
        return None
    try:
        parent = _CURRENT.get()
        span = Span(recorder, kind, parent)
        recorder.write({"event": "start", "id": span.id, "parent_id": parent.id if parent else None, "kind": kind,
                        "at": _now(), **{k: _clean(v, recorder) for k, v in fields.items()}})
        return span
    except Exception as exc:
        recorder.fail(exc)
        return None


@contextmanager
def span(kind: str, **fields: Any) -> Iterator[Span | _NullSpan]:
    opened = _open(kind, fields)
    if opened is None:
        yield NULL
        return
    token = _CURRENT.set(opened)
    error: BaseException | None = None
    try:
        yield opened
    except BaseException as exc:
        error = exc
        raise
    finally:
        try:
            _CURRENT.reset(token)
        except ValueError:  # reset from another context: restore the parent explicitly
            _CURRENT.set(opened.parent)
        opened.close(error)


def annotate(**fields: Any) -> None:
    """Add fields to the innermost open span (recorded with its `end`)."""
    current = _CURRENT.get()
    if current is not None and active():
        current.set(**fields)


def emit(kind: str, **fields: Any) -> None:
    """A single event under the innermost open span."""
    recorder = _RECORDER.get()
    if recorder is None or recorder.failed:
        return
    try:
        parent = _CURRENT.get()
        recorder.write({"event": "point", "id": f"{kind}-{uuid.uuid4().hex[:10]}",
                        "parent_id": parent.id if parent else None, "kind": kind, "at": _now(),
                        **{k: _clean(v, recorder) for k, v in fields.items()}})
    except Exception as exc:
        recorder.fail(exc)


# --- solver attempts (a loop with many exits: one open attempt at a time) --------------------------------------

class _AttemptSequence:
    def __init__(self, parent: Span | None) -> None:
        self.parent = parent
        self.current: Span | None = None

    def close_current(self) -> None:
        if self.current is not None:
            self.current.close()
            self.current = None
            _CURRENT.set(self.parent)


@contextmanager
def attempts() -> Iterator[None]:
    """Scope for `next_attempt`; closes the last attempt however the loop ends."""
    if not active():
        yield
        return
    sequence = _AttemptSequence(_CURRENT.get())
    token = _ATTEMPTS.set(sequence)
    try:
        yield
    finally:
        try:
            sequence.close_current()
        finally:
            _ATTEMPTS.reset(token)


def next_attempt(**fields: Any) -> None:
    """Close the previous solver attempt (if any) and open the next; later spans nest under it."""
    sequence = _ATTEMPTS.get()
    if sequence is None or not active():
        return
    sequence.close_current()
    _CURRENT.set(sequence.parent)
    opened = _open("solve_attempt", fields)
    if opened is not None:
        sequence.current = opened
        _CURRENT.set(opened)


def annotate_attempt(**fields: Any) -> None:
    sequence = _ATTEMPTS.get()
    if sequence is not None and sequence.current is not None and active():
        sequence.current.set(**fields)


def end_attempts() -> None:
    sequence = _ATTEMPTS.get()
    if sequence is not None:
        sequence.close_current()
