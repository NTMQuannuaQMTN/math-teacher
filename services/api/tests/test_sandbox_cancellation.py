"""Cancellation contract of app.tools.sandbox (run_check and run_stream, and the equality/modular callers).

When CancelledError reaches the caller, the worker has finished its cleanup:
- the child is dead and reaped;
- its pipe is closed;
- its PID is no longer in `sandbox._running`;
- its slot is free.

A cancellation that arrives while waiting for a slot starts no child. The ordering tests hold the worker inside
`_stop` with thread events, so they observe the order of events directly instead of relying on timing.
"""

from __future__ import annotations

import asyncio
import os
import signal
import threading
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import suppress
from dataclasses import dataclass, field
from typing import Any

import pytest

from app.solvers.schemas import ModelSolution
from app.tools import sandbox
from app.verification import equality_claims as eq
from app.verification import modular_claims
from tests.test_equality_provenance import G8, G8_PROBLEM
from tests.test_modular_claims import steps_solution
from tests.test_modular_hardening import REFUTED_FIRST

HEAVY = {"ranges": {v: [1, 37] for v in "abcd"}, "conditions": ["binomial(a*b*c, d) > 0"], "count": 1}
QUICK = {"variables": [], "expression": "2+2", "expected": "4"}
SAFETY_SECONDS = 10.0  # only so that a failing test cannot hang the suite; never reached when the code is right


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _capacity() -> int:
    """Free slots, measured without blocking (and given back)."""
    taken = 0
    while taken < 3 and sandbox._slots.acquire(blocking=False):
        taken += 1
    for _ in range(taken):
        sandbox._slots.release()
    return taken


async def _until(condition: Callable[[], bool], seconds: float = SAFETY_SECONDS) -> None:
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "condition not reached"
        await asyncio.sleep(0.005)


async def _yield_loop(times: int = 20) -> None:
    for _ in range(times):
        await asyncio.sleep(0)


async def _settle(*tasks: asyncio.Future[Any]) -> None:
    for task in tasks:
        if not task.done():
            task.cancel()
        with suppress(BaseException):
            await task


@dataclass
class Gate:
    entered: threading.Event = field(default_factory=threading.Event)
    release: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    pids: list[int] = field(default_factory=list)


@pytest.fixture
async def warm() -> None:
    """Start the forkserver first, so that start-up is not part of what a test observes."""
    assert (await modular_claims.analyse_bounded(steps_solution("Ta có $1 \\equiv 1 \\pmod{2}$."))).status == \
        "complete"


@pytest.fixture(autouse=True)
async def no_leftovers() -> AsyncIterator[None]:
    """After every test: nothing this test started may stay tracked or alive (killed here so the suite goes on)."""
    before = set(sandbox._running)
    yield
    end = time.monotonic() + SAFETY_SECONDS
    # `_running` is changed by worker threads; there is no event to await, so poll it (bounded).
    while sandbox._running - before and time.monotonic() < end:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    leftover = sandbox._running - before
    for pid in leftover:
        with suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
    assert not leftover, f"tracked after the test: {leftover}"


@pytest.fixture
def gated_stop(monkeypatch: pytest.MonkeyPatch) -> Iterator[Gate]:
    """Hold the worker at the start of its cleanup (child still running) until the test releases it."""
    real = sandbox._stop
    gate = Gate()

    def stop(process: Any, parent: Any) -> None:
        gate.pids.append(process.pid)
        gate.entered.set()
        gate.release.wait(SAFETY_SECONDS)
        real(process, parent)
        gate.done.set()

    monkeypatch.setattr(sandbox, "_stop", stop)
    yield gate
    gate.release.set()


@pytest.fixture
def spin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sandbox.STREAMS, "modular_analysis", "tests.modular_slow_targets:spin")
    monkeypatch.setitem(sandbox.STREAMS, "equality_analysis", "tests.equality_slow_targets:counterexample_then_spin")


def _caller(kind: str) -> Callable[[], Awaitable[Any]]:
    if kind == "run_check":
        return lambda: sandbox.run_check("count", HEAVY, limit_seconds=60)
    if kind == "run_stream":
        payload = {"solution": steps_solution(REFUTED_FIRST).model_dump(mode="json")}
        return lambda: sandbox.run_stream("modular_analysis", payload, 60)
    if kind == "modular":
        return lambda: modular_claims.analyse_bounded(steps_solution(REFUTED_FIRST), deadline_seconds=60)
    return lambda: eq.analyse_bounded(G8_PROBLEM, ModelSolution.model_validate(G8["solution"]), deadline_seconds=60)


# --- 1. the ordering: cancellation completes only after cleanup ----------------------------------------------------

@pytest.mark.parametrize("kind", ["run_check", "run_stream", "modular", "equality"])
async def test_cancellation_returns_only_after_the_child_is_reaped_and_untracked(
        warm: None, spin: None, gated_stop: Gate, kind: str) -> None:
    task = asyncio.ensure_future(_caller(kind)())
    try:
        await _until(lambda: bool(sandbox._running))
        (pid,) = sandbox._running
        task.cancel()
        await _until(gated_stop.entered.is_set)  # the worker saw the cancellation and is about to clean up
        await _yield_loop()
        assert not task.done(), "cancellation completed while the worker had not cleaned up yet"
        assert _alive(pid) and pid in sandbox._running  # cleanup genuinely still pending
        gated_stop.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert gated_stop.done.is_set()
        assert not _alive(pid) and sandbox._running == set() and _capacity() == 2
    finally:
        gated_stop.release.set()
        await _settle(task)


@pytest.mark.parametrize("kind", ["run_check", "run_stream"])
async def test_cancellation_right_after_natural_completion_still_waits_for_cleanup(
        warm: None, gated_stop: Gate, kind: str) -> None:
    payload = {"solution": steps_solution(REFUTED_FIRST).model_dump(mode="json")}
    task = asyncio.ensure_future(sandbox.run_check("value", QUICK) if kind == "run_check"
                                 else sandbox.run_stream("modular_analysis", payload, 60))
    try:
        await _until(gated_stop.entered.is_set)  # the result is in; cleanup has not started
        task.cancel()
        await _yield_loop()
        assert not task.done()
        gated_stop.release.set()
        with pytest.raises(asyncio.CancelledError):  # the caller was cancelled: no result is handed back
            await task
        (pid,) = gated_stop.pids
        assert not _alive(pid) and sandbox._running == set() and _capacity() == 2
    finally:
        gated_stop.release.set()
        await _settle(task)


async def test_repeated_cancellation_neither_strands_resources_nor_ends_before_cleanup(
        warm: None, gated_stop: Gate) -> None:
    task = asyncio.ensure_future(sandbox.run_check("count", HEAVY, limit_seconds=60))
    try:
        await _until(lambda: bool(sandbox._running))
        (pid,) = sandbox._running
        task.cancel()
        await _until(gated_stop.entered.is_set)
        for _ in range(3):
            task.cancel()
            await _yield_loop(5)
        assert not task.done()
        gated_stop.release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        assert not _alive(pid) and sandbox._running == set() and _capacity() == 2
    finally:
        gated_stop.release.set()
        await _settle(task)


# --- 2. cancellation while waiting for a slot ----------------------------------------------------------------------

@pytest.mark.parametrize("kind", ["run_check", "run_stream"])
async def test_cancellation_while_waiting_for_a_slot_starts_no_child_and_frees_the_worker(
        warm: None, monkeypatch: pytest.MonkeyPatch, kind: str) -> None:
    starts: list[Any] = []
    entered, finished = threading.Event(), threading.Event()
    real_start = sandbox._start
    name = "_run_blocking" if kind == "run_check" else "_stream_blocking"
    real_worker = getattr(sandbox, name)

    def start(*args: Any) -> Any:
        starts.append(args)
        return real_start(*args)

    def worker(*args: Any) -> Any:
        entered.set()
        try:
            return real_worker(*args)
        finally:
            finished.set()

    monkeypatch.setattr(sandbox, "_start", start)
    monkeypatch.setattr(sandbox, name, worker)
    held = [sandbox._slots.acquire(timeout=1) for _ in range(2)]
    assert all(held)
    payload = {"solution": steps_solution(REFUTED_FIRST).model_dump(mode="json")}
    task = asyncio.ensure_future(sandbox.run_check("count", HEAVY, limit_seconds=60) if kind == "run_check"
                                 else sandbox.run_stream("modular_analysis", payload, 60))
    try:
        await _until(entered.is_set)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(asyncio.shield(task), SAFETY_SECONDS)  # bounded; the task itself is cancelled
        assert finished.is_set(), "the worker was still waiting for a slot after cancellation completed"
        assert starts == []
    finally:
        for _ in held:
            sandbox._slots.release()
        await _settle(task)
    assert starts == [] and _capacity() == 2 and sandbox._running == set()


# --- 3. concurrency, capacity and responsiveness -------------------------------------------------------------------

async def test_cancelling_one_check_leaves_a_concurrent_one_running_and_tracked(warm: None, spin: None) -> None:
    payload = {"solution": steps_solution(REFUTED_FIRST).model_dump(mode="json")}
    first = asyncio.ensure_future(sandbox.run_stream("modular_analysis", payload, 60))
    await _until(lambda: len(sandbox._running) == 1)
    (first_pid,) = sandbox._running
    second = asyncio.ensure_future(sandbox.run_stream("modular_analysis", payload, 60))
    try:
        await _until(lambda: len(sandbox._running) == 2)
        (second_pid,) = sandbox._running - {first_pid}
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert not _alive(first_pid) and sandbox._running == {second_pid} and _alive(second_pid)
        assert not second.done() and _capacity() == 1
        ok = await sandbox.run_check("value", QUICK)  # the freed slot is usable at once
        assert ok["ok"], ok
        assert _alive(second_pid) and sandbox._running == {second_pid} and not second.done()
        second.cancel()
        with pytest.raises(asyncio.CancelledError):
            await second
        assert not _alive(second_pid) and sandbox._running == set() and _capacity() == 2
        both = await asyncio.gather(sandbox.run_check("value", QUICK), sandbox.run_check("value", QUICK))
        assert all(r["ok"] for r in both) and _capacity() == 2
    finally:
        await _settle(first, second)


async def test_the_event_loop_stays_responsive_while_cancellation_waits_for_cleanup(
        warm: None, gated_stop: Gate) -> None:
    gaps: list[float] = []

    async def ticker() -> None:
        last = time.monotonic()
        while True:
            await asyncio.sleep(0.01)
            now = time.monotonic()
            gaps.append(now - last)
            last = now

    task = asyncio.ensure_future(sandbox.run_check("count", HEAVY, limit_seconds=60))
    beat = asyncio.ensure_future(ticker())
    try:
        await _until(lambda: bool(sandbox._running))
        task.cancel()
        await _until(gated_stop.entered.is_set)
        started = time.monotonic()
        asyncio.get_running_loop().call_later(0.3, gated_stop.release.set)
        with pytest.raises(asyncio.CancelledError):
            await task
        assert time.monotonic() - started >= 0.25  # it really waited for the (held) cleanup …
        assert gaps and max(gaps) < 0.15  # … without blocking the loop
        assert sandbox._running == set() and _capacity() == 2
    finally:
        gated_stop.release.set()
        await _settle(task, beat)


# --- 4. cancellation at many points around natural completion: the invariants always hold ------------------------

async def test_cancellation_at_any_moment_never_leaves_a_tracked_child_or_a_taken_slot(warm: None) -> None:
    outcomes = {"result": 0, "cancelled": 0}
    for step in range(30):
        task = asyncio.ensure_future(sandbox.run_check("value", QUICK))
        await asyncio.sleep(step * 0.002)
        task.cancel()
        try:
            result = await task
            assert result["ok"]
            outcomes["result"] += 1
        except asyncio.CancelledError:
            outcomes["cancelled"] += 1
        assert sandbox._running == set() and _capacity() == 2, step
    assert sum(outcomes.values()) == 30
