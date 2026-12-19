import pytest

from redo_ledger.engine import Engine
from redo_ledger.invariants import check_invariants
from redo_ledger.log import FileEventLog, InMemoryEventLog
from redo_ledger.types import ManualClock, SimulatedCrash

POINTS = [
    "before_step_started",
    "after_step_started",
    "after_effect_before_completed",
    "after_step_completed",
]


def crash_at(point, nth):
    """Hook that raises SimulatedCrash the nth time `point` is reached."""
    seen = {"n": 0}

    def hook(name):
        if name == point:
            seen["n"] += 1
            if seen["n"] == nth:
                raise SimulatedCrash(f"{point}#{nth}")

    return hook


def bal(engine):
    s = engine.get_state()
    return {k: (v.balance_cents, v.held_cents) for k, v in s.accounts.items()}


def check(engine, log):
    check_invariants(engine.get_state(), log.read_all())


def test_crash_at_every_point_of_every_step_then_recover():
    for point in POINTS:
        for nth in (1, 2, 3):  # reserve, commit, finish
            log = InMemoryEventLog()
            setup = Engine(log, ManualClock())
            setup.open_account("a", 100)
            setup.open_account("b", 10)
            crashing = Engine(log, ManualClock(), crash_hook=crash_at(point, nth))
            crashing.start_transfer("w", "a", "b", 30)
            with pytest.raises(SimulatedCrash):
                crashing.run("w")
            check(setup, log)  # the log is consistent even right after the crash

            restarted = Engine(log, ManualClock())
            restarted.recover()
            label = f"{point} #{nth}"
            assert restarted.get_state().workflows["w"].status == "COMPLETED", label
            assert bal(restarted) == {"a": (70, 0), "b": (40, 0)}, label
            check(restarted, log)


def test_recover_several_unfinished_workflows_at_once(tmp_path):
    log = FileEventLog(str(tmp_path / "log.jsonl"))
    e = Engine(log, ManualClock())
    e.open_account("a", 100)
    e.open_account("b", 100)
    e.open_account("c", 5)
    for wid, src, dst, amt in [("w1", "a", "b", 10), ("w2", "b", "a", 20), ("w3", "c", "a", 50)]:
        e.start_transfer(wid, src, dst, amt)
    e._run_step("w1", "reserve")  # w1 half done, w2 and w3 not started
    with pytest.raises(SimulatedCrash):
        Engine(log, ManualClock(), crash_hook=crash_at("after_step_started", 1)).run("w2")

    restarted = Engine(FileEventLog(str(tmp_path / "log.jsonl")), ManualClock())
    restarted.recover()
    state = restarted.get_state()
    assert {w.workflow_id: w.status for w in state.workflows.values()} == {
        "w1": "COMPLETED", "w2": "COMPLETED", "w3": "FAILED",
    }
    assert bal(restarted) == {"a": (110, 0), "b": (90, 0), "c": (5, 0)}
    check(restarted, restarted.log)


def test_recover_with_nothing_to_do_changes_nothing():
    log = InMemoryEventLog()
    e = Engine(log, ManualClock())
    e.open_account("a", 1)
    e.recover()
    assert len(log.read_all()) == 1


def test_recover_finishes_a_failure_that_was_cut_off():
    # StepFailed is on the log but the engine stopped before releasing the hold.
    log = InMemoryEventLog()
    e = Engine(log, ManualClock())
    e.open_account("a", 100)
    e.open_account("b", 0)
    e.start_transfer("w", "a", "b", 30)
    e._run_step("w", "reserve")
    log.append(ts=0, workflow_id="w", type="StepFailed",
               data={"step": "commit", "key": "w:commit", "reason": "BOOM"})
    Engine(log, ManualClock()).recover()
    s = Engine(log, ManualClock()).get_state()
    assert (s.workflows["w"].status, s.accounts["a"].held_cents) == ("FAILED", 0)
    check_invariants(s, log.read_all())
