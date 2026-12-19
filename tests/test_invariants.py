import dataclasses

import pytest

from helpers import Events
from redo_ledger.fold import fold
from redo_ledger.invariants import InvariantViolation, check_invariants


def base():
    return Events().opened("a", 100).opened("b", 50).started("w", "a", "b", 30)


def check(events, tamper=None):
    state = fold(events)
    if tamper:
        tamper(state)
    check_invariants(state, events)


def expect_violation(number, events, tamper=None):
    with pytest.raises(InvariantViolation, match=f"invariant {number} "):
        check(events, tamper)


def test_good_log_passes():
    ev = base().completed("w", "reserve", "a", "b", 30).completed("w", "commit", "a", "b", 30)
    check(ev.list)
    check(Events().list)


def test_1_conservation():
    def tamper(s):
        s.accounts["a"].balance_cents += 1

    expect_violation(1, base().list, tamper)


def test_2_negative_balance():
    ev = Events().opened("a", 10).opened("b", 0).started("w", "a", "b", 30)
    ev.completed("w", "commit", "a", "b", 30)  # commit with no funds, a goes to -20
    expect_violation(2, ev.list)


def test_3_held_matches_running_transfers():
    def tamper(s):
        s.accounts["a"].held_cents = 5

    expect_violation(3, base().list, tamper)


def test_4_duplicate_effect():
    ev = base().completed("w", "finish", "a", "b", 30).completed("w", "finish", "a", "b", 30)
    expect_violation(4, ev.list)


def test_5_seq_gap():
    events = base().list
    events[2] = dataclasses.replace(events[2], seq=9)
    expect_violation(5, events)


def test_6_replay_differs_from_state():
    def tamper(s):
        s.workflows["w"].reason = "not in the log"

    expect_violation(6, base().list, tamper)
