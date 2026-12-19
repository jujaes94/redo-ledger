import pytest

from helpers import Events
from redo_ledger.fold import fold


def base():
    return Events().opened("a", 100).opened("b", 50).started("w", "a", "b", 30)


def balances(state):
    return {k: (v.balance_cents, v.held_cents) for k, v in state.accounts.items()}


def test_fold_table():
    cases = [
        ("opened only", Events().opened("a", 100).opened("b", 50), {"a": (100, 0), "b": (50, 0)}, None),
        ("started", base(), {"a": (100, 0), "b": (50, 0)}, "RUNNING"),
        ("reserved", base().completed("w", "reserve", "a", "b", 30), {"a": (100, 30), "b": (50, 0)}, "RUNNING"),
        (
            "committed",
            base().completed("w", "reserve", "a", "b", 30).completed("w", "commit", "a", "b", 30),
            {"a": (70, 0), "b": (80, 0)},
            "RUNNING",
        ),
        (
            "completed",
            base()
            .completed("w", "reserve", "a", "b", 30)
            .completed("w", "commit", "a", "b", 30)
            .completed("w", "finish", "a", "b", 30)
            .add("WorkflowCompleted", "w"),
            {"a": (70, 0), "b": (80, 0)},
            "COMPLETED",
        ),
        (
            "released and failed",
            base()
            .completed("w", "reserve", "a", "b", 30)
            .add("StepFailed", "w", step="commit", key="w:commit", reason="BOOM")
            .released("w", "a", 30)
            .add("WorkflowFailed", "w", reason="BOOM"),
            {"a": (100, 0), "b": (50, 0)},
            "FAILED",
        ),
    ]
    for name, events, want_balances, want_status in cases:
        state = fold(events.list)
        assert balances(state) == want_balances, name
        if want_status:
            assert state.workflows["w"].status == want_status, name


def test_fold_twice_is_identical():
    events = base().completed("w", "reserve", "a", "b", 30).list
    assert fold(events) == fold(events)


def test_event_after_terminal_is_rejected():
    events = base().add("WorkflowFailed", "w", reason="X").add("StepStarted", "w", step="reserve")
    with pytest.raises(ValueError):
        fold(events.list)
