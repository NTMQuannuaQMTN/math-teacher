"""Session spending allowance for diagnostic runs. OFF by default.

When a diagnostic script activates a `SpendGuard` with `guarding(...)`, every provider request passes through
`before_reserve` in the gateway (`LLMGateway._metered_call`, the only place the app calls a provider). The request is
refused BEFORE anything is reserved or sent if

    prior session spend + charged in this run + every pending reservation + this reservation > cap.

Pending reservations count at their full reserved amount until settled; an aborted call stays pending (conservative).
A refusal raises `SessionAllowanceExceeded`, a `BudgetExceeded`, so the solve stops the same way it does when the
daily budget is spent: the examiner, editor and hints treat it as "no budget", the solve loop stops revising, and a
stage with no budget handling ends the run. Without an active guard every hook is a no-op.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Any

from ..errors import BudgetExceeded


class SessionAllowanceExceeded(BudgetExceeded):
    code = "session_allowance_exceeded"
    message = "Diagnostic session allowance reached; the request was not sent."


class SpendGuard:
    def __init__(self, cap_sgd: Decimal, prior_sgd: Decimal = Decimal(0)) -> None:
        self.cap = Decimal(cap_sgd)
        self.prior = Decimal(prior_sgd)  # spent and reserved by earlier runs of the session (from the ledger)
        self.charged = Decimal(0)
        self.pending: dict[uuid.UUID, Decimal] = {}
        self.requests = 0
        self.refused: list[dict[str, Any]] = []

    def committed_and_pending(self) -> Decimal:
        return self.prior + self.charged + sum(self.pending.values(), Decimal(0))

    def remaining(self) -> Decimal:
        return self.cap - self.committed_and_pending()

    def before_reserve(self, amount: Decimal, *, purpose: str, model: str) -> None:
        total = self.committed_and_pending()
        if total + amount > self.cap:
            self.refused.append({"purpose": purpose, "model": model, "reservation_sgd": str(amount),
                                 "session_total_sgd": str(total), "cap_sgd": str(self.cap)})
            raise SessionAllowanceExceeded(details={"purpose": purpose, "reservation_sgd": str(amount),
                                                    "session_total_sgd": str(total), "cap_sgd": str(self.cap)})
        self.requests += 1

    def reserved(self, reservation_id: uuid.UUID, amount: Decimal) -> None:
        self.pending[reservation_id] = Decimal(amount)

    def settled(self, reservation_id: uuid.UUID, charged: Decimal) -> None:
        self.pending.pop(reservation_id, None)
        self.charged += Decimal(charged)

    def released(self, reservation_id: uuid.UUID) -> None:
        self.pending.pop(reservation_id, None)

    def snapshot(self) -> dict[str, Any]:
        return {"cap_sgd": str(self.cap), "prior_sgd": str(self.prior), "charged_this_run_sgd": str(self.charged),
                "pending_sgd": str(sum(self.pending.values(), Decimal(0))), "pending_count": len(self.pending),
                "requests_allowed": self.requests, "requests_refused": len(self.refused), "refused": self.refused,
                "remaining_sgd": str(self.remaining())}


_GUARD: ContextVar[SpendGuard | None] = ContextVar("diagnostic_spend_guard", default=None)


@contextmanager
def guarding(guard: SpendGuard) -> Iterator[SpendGuard]:
    token = _GUARD.set(guard)
    try:
        yield guard
    finally:
        _GUARD.reset(token)


def before_reserve(amount: Decimal, *, purpose: str, model: str) -> None:
    guard = _GUARD.get()
    if guard is not None:
        guard.before_reserve(amount, purpose=purpose, model=model)


def reserved(reservation_id: uuid.UUID, amount: Decimal) -> None:
    guard = _GUARD.get()
    if guard is not None:
        guard.reserved(reservation_id, amount)


def settled(reservation_id: uuid.UUID, charged: Decimal) -> None:
    guard = _GUARD.get()
    if guard is not None:
        guard.settled(reservation_id, charged)


def released(reservation_id: uuid.UUID) -> None:
    guard = _GUARD.get()
    if guard is not None:
        guard.released(reservation_id)
