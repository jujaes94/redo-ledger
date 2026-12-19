import pytest

from redo_ledger.engine import Engine, ValidationError
from redo_ledger.invariants import check_invariants
from redo_ledger.log import InMemoryEventLog
from redo_ledger.types import ManualClock, StepError


def make(hook=None):
    log = InMemoryEventLog()
    kwargs = {"crash_hook": hook} if hook else {}
    engine = Engine(log, ManualClock(), **kwargs)
    engine.open_account("a", 100)
    engine.open_account("b", 10)
    return engine, log


def done(engine, log):
    check_invariants(engine.get_state(), log.read_all())


def bal(engine):
    s = engine.get_state()
    return {k: (v.balance_cents, v.held_cents) for k, v in s.accounts.items()}


def types(log, wf="w"):
    return [e.type for e in log.read_workflow(wf)]


def test_happy_path():
    engine, log = make()
    engine.start_transfer("w", "a", "b", 30)
    wf = engine.run("w")
    assert wf.status == "COMPLETED"
    assert bal(engine) == {"a": (70, 0), "b": (40, 0)}
    assert types(log) == [
        "WorkflowStarted",
        "StepStarted", "StepCompleted",
        "StepStarted", "StepCompleted",
        "StepStarted", "StepCompleted",
        "WorkflowCompleted",
    ]
    done(engine, log)


def test_insufficient_funds_fails_without_changes():
    engine, log = make()
    engine.start_transfer("w", "a", "b", 101)
    wf = engine.run("w")
    assert (wf.status, wf.reason) == ("FAILED", "INSUFFICIENT_FUNDS")
    assert bal(engine) == {"a": (100, 0), "b": (10, 0)}
    assert "HoldReleased" not in types(log)
    done(engine, log)


def test_held_money_is_not_available():
    engine, log = make()
    engine.start_transfer("w1", "a", "b", 80)
    engine._run_step("w1", "reserve")  # 80 held
    engine.start_transfer("w2", "a", "b", 30)
    assert engine.run("w2").reason == "INSUFFICIENT_FUNDS"
    assert bal(engine)["a"] == (100, 80)
    done(engine, log)


def test_failure_after_reserve_releases_hold():
    calls = []

    def hook(name):
        calls.append(name)
        # fail while running the commit step (the second step)
        if name == "after_effect_before_completed" and calls.count("before_step_started") == 2:
            raise StepError("BOOM")

    engine, log = make(hook)
    engine.start_transfer("w", "a", "b", 30)
    wf = engine.run("w")
    assert (wf.status, wf.reason) == ("FAILED", "BOOM")
    assert bal(engine) == {"a": (100, 0), "b": (10, 0)}
    assert types(log)[-4:] == ["StepStarted", "StepFailed", "HoldReleased", "WorkflowFailed"]
    done(engine, log)


def test_running_a_step_twice_changes_balances_once():
    engine, log = make()
    engine.start_transfer("w", "a", "b", 30)
    for step in ("reserve", "reserve", "commit", "commit"):
        engine._run_step("w", step)
    assert bal(engine) == {"a": (70, 0), "b": (40, 0)}
    assert types(log).count("StepCompleted") == 2
    done(engine, log)


def test_run_finished_workflow_does_nothing_and_unknown_workflow_errors():
    engine, log = make()
    engine.start_transfer("w", "a", "b", 30)
    engine.run("w")
    n = len(log.read_all())
    engine.run("w")
    assert len(log.read_all()) == n
    with pytest.raises(ValidationError):
        engine.run("nope")


def test_run_all_runs_every_unfinished_workflow():
    engine, log = make()
    engine.start_transfer("w1", "a", "b", 10)
    engine.start_transfer("w2", "b", "a", 5)
    engine.run_all()
    assert {w.status for w in engine.get_state().workflows.values()} == {"COMPLETED"}
    assert bal(engine) == {"a": (95, 0), "b": (15, 0)}
    done(engine, log)


def test_hook_points_are_called_in_order():
    calls = []
    engine, log = make(calls.append)
    engine.start_transfer("w", "a", "b", 30)
    engine.run("w")
    one_step = [
        "before_step_started", "after_step_started",
        "after_effect_before_completed", "after_step_completed",
    ]
    assert calls == one_step * 3
