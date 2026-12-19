"""Invariant checker (spec section 7)."""

from __future__ import annotations

from collections import Counter

from .fold import fold
from .types import ACCOUNT_OPENED, RUNNING, STEP_COMPLETED, Event, State


class InvariantViolation(AssertionError):
    pass


def check_invariants(state: State, events: list[Event]) -> None:
    """Raise InvariantViolation on the first violated invariant."""
    _seq_is_gapless(events)  # 5
    _conservation(state, events)  # 1
    _no_negatives(state)  # 2
    _held_matches_running_transfers(state)  # 3
    _no_duplicate_effects(events)  # 4
    _replay_matches_state(state, events)  # 6


def _fail(n: int, name: str, msg: str) -> None:
    raise InvariantViolation(f"invariant {n} ({name}) violated: {msg}")


def _conservation(state: State, events: list[Event]) -> None:
    opened = sum(e.data["balance_cents"] for e in events if e.type == ACCOUNT_OPENED)
    total = sum(a.balance_cents for a in state.accounts.values())
    if total != opened:
        _fail(1, "conservation", f"balances sum to {total}, opened {opened}")


def _no_negatives(state: State) -> None:
    for a in state.accounts.values():
        if a.balance_cents < 0:
            _fail(2, "no negatives", f"account {a.account_id} balance {a.balance_cents}")
        if a.held_cents < 0:
            _fail(2, "no negatives", f"account {a.account_id} held {a.held_cents}")


def _held_matches_running_transfers(state: State) -> None:
    expected = {a: 0 for a in state.accounts}
    for wf in state.workflows.values():
        if wf.status == RUNNING and wf.reserved and not wf.committed and not wf.released:
            expected[wf.source] += wf.amount_cents
    for a in state.accounts.values():
        if a.held_cents != expected[a.account_id]:
            _fail(
                3,
                "held matches running transfers",
                f"account {a.account_id} held {a.held_cents}, expected {expected[a.account_id]}",
            )


def _no_duplicate_effects(events: list[Event]) -> None:
    keys = Counter(e.data["key"] for e in events if e.type == STEP_COMPLETED)
    for key, n in keys.items():
        if n > 1:
            _fail(4, "no duplicate effects", f"step {key} completed {n} times")


def _seq_is_gapless(events: list[Event]) -> None:
    for i, e in enumerate(events, start=1):
        if e.seq != i:
            _fail(5, "gapless seq", f"expected seq {i}, found {e.seq}")


def _replay_matches_state(state: State, events: list[Event]) -> None:
    if fold(events) != state:
        _fail(6, "replay", "replaying the log gives a different state")
