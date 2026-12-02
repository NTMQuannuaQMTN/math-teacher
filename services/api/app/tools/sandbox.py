"""Run mathematical checks in a separate process with a hard timeout (and a memory cap on Linux).

SymPy can take unbounded time on some inputs, so no check ever runs in the API process. Checks are named
functions from `app.tools.checks.REGISTRY` that take and return JSON-compatible data; nothing from a model is
ever executed as code. A forkserver with SymPy preloaded keeps start-up around tens of milliseconds.

`run_stream` runs a named GENERATOR (STREAMS) the same way and collects what it yields as it goes, under one
wall-clock deadline that also counts the wait for a free slot: on timeout the child is killed and the items already
received are returned (status "timeout"). Cancelling the awaiting task (either function) kills the child within
POLL_SECONDS instead of letting it run on to its own timeout. The waiting is done in a worker thread that only polls
a pipe, so the event loop is never blocked by the computation.
"""

from __future__ import annotations

import asyncio
import importlib
import multiprocessing as mp
import sys
import threading
import time
from dataclasses import dataclass, field
from multiprocessing.connection import Connection
from typing import Any

DEFAULT_TIMEOUT = 10.0
MEMORY_LIMIT_BYTES = 1024 * 1024 * 1024
POLL_SECONDS = 0.05
# Named generators run by `run_stream` ("module:function"); like REGISTRY, never anything built from model text.
STREAMS: dict[str, str] = {"modular_analysis": "app.verification.modular_claims:stream_analysis",
                           "equality_analysis": "app.verification.equality_claims:stream_analysis"}
_PRELOAD = ["app.tools.checks", "app.verification.modular_claims", "app.verification.equality_claims"]
_running: set[int] = set()  # pids of live check processes (observability and tests)

_context: Any = None
# A thread semaphore (not asyncio): it is acquired inside the worker thread and is loop-independent.
_slots = threading.BoundedSemaphore(2)


def _ctx() -> Any:
    global _context
    if _context is None:
        method = "forkserver" if "forkserver" in mp.get_all_start_methods() else "spawn"
        ctx = mp.get_context(method)
        if method == "forkserver":
            ctx.set_forkserver_preload(_PRELOAD)
        _context = ctx
    return _context


def _child(conn: Connection, name: str, payload: dict[str, Any]) -> None:
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    try:
        from app.tools.checks import REGISTRY

        conn.send({"ok": True, "result": REGISTRY[name](payload)})
    except MemoryError:
        conn.send({"ok": False, "error": "memory_limit"})
    except Exception as exc:  # report, never crash silently
        conn.send({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
    finally:
        conn.close()


def _run_blocking(name: str, payload: dict[str, Any], timeout: float, cancel: threading.Event) -> dict[str, Any]:
    with _slots:
        return _run_in_process(name, payload, timeout, cancel)


def _start(target: Any, args: tuple[Any, ...]) -> tuple[Any, Connection]:
    ctx = _ctx()
    parent, child = ctx.Pipe(duplex=False)
    process = ctx.Process(target=target, args=(child, *args), daemon=True)
    process.start()
    _running.add(process.pid)
    child.close()
    return process, parent


def _stop(process: Any, parent: Connection) -> None:
    if process.is_alive():
        process.kill()
    process.join(1)
    _running.discard(process.pid)
    parent.close()


def _run_in_process(name: str, payload: dict[str, Any], timeout: float, cancel: threading.Event) -> dict[str, Any]:
    process, parent = _start(_child, (name, payload))
    end = time.monotonic() + timeout
    try:
        while not cancel.is_set():
            remaining = end - time.monotonic()
            if remaining <= 0:
                return {"ok": False, "error": "timeout"}
            if parent.poll(min(POLL_SECONDS, remaining)):
                try:
                    message: dict[str, Any] = parent.recv()
                    return message
                except EOFError:
                    return {"ok": False, "error": "crashed"}
        return {"ok": False, "error": "cancelled"}
    finally:
        _stop(process, parent)


async def run_check(name: str, payload: dict[str, Any], limit_seconds: float = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Run REGISTRY[name](payload) in an isolated process. Returns {"ok": bool, "result"|"error": ...}."""
    cancel = threading.Event()
    try:
        return await asyncio.to_thread(_run_blocking, name, payload, limit_seconds, cancel)
    except asyncio.CancelledError:
        cancel.set()  # the worker thread kills the child at its next poll
        raise


# --- streaming checks ------------------------------------------------------------------------------------------------

def _stream_child(conn: Connection, target: str, payload: dict[str, Any]) -> None:
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT_BYTES, MEMORY_LIMIT_BYTES))
    try:
        module, function = target.split(":")
        for item in getattr(importlib.import_module(module), function)(payload):
            conn.send({"item": item})
        conn.send({"done": True})
    except MemoryError:
        conn.send({"error": "memory_limit"})
    except Exception as exc:  # report, never crash silently
        conn.send({"error": f"{type(exc).__name__}: {str(exc)[:300]}"})
    finally:
        conn.close()


@dataclass
class StreamOutcome:
    status: str  # "complete" | "timeout" | "error" | "cancelled" (the last is never returned to an awaiting caller)
    items: list[Any] = field(default_factory=list)
    error: str | None = None
    seconds: float = 0.0
    pid: int | None = None


def _stream_blocking(target: str, payload: dict[str, Any], deadline: float, cancel: threading.Event) -> StreamOutcome:
    started = time.monotonic()
    end = started + deadline
    items: list[Any] = []

    def outcome(status: str, error: str | None = None, pid: int | None = None) -> StreamOutcome:
        return StreamOutcome(status, items, error, round(time.monotonic() - started, 3), pid)

    # The wait for a free slot counts against the same deadline.
    if not _slots.acquire(timeout=max(0.0, end - time.monotonic())):
        return outcome("timeout", "no free checker slot before the deadline")
    try:
        if cancel.is_set():
            return outcome("cancelled")
        process, parent = _start(_stream_child, (target, payload))
        try:
            while not cancel.is_set():
                remaining = end - time.monotonic()
                if remaining <= 0:
                    return outcome("timeout", f"deadline {deadline:g} s", process.pid)
                if not parent.poll(min(POLL_SECONDS, remaining)):
                    continue
                try:
                    message = parent.recv()
                except EOFError:
                    return outcome("error", "crashed", process.pid)
                if "item" in message:
                    items.append(message["item"])
                elif message.get("done"):
                    return outcome("complete", pid=process.pid)
                else:
                    return outcome("error", str(message.get("error")), process.pid)
            return outcome("cancelled", pid=process.pid)
        finally:
            _stop(process, parent)
    finally:
        _slots.release()


async def run_stream(name: str, payload: dict[str, Any], deadline_seconds: float) -> StreamOutcome:
    """Run the generator STREAMS[name](payload) in an isolated process under one total deadline (slot wait,
    start-up, all the work). Items yielded before a timeout or an error are returned with that status."""
    cancel = threading.Event()
    try:
        return await asyncio.to_thread(_stream_blocking, STREAMS[name], payload, deadline_seconds, cancel)
    except asyncio.CancelledError:
        cancel.set()  # the worker thread kills the child at its next poll
        raise
