import pytest

from redo_ledger.engine import Engine, ValidationError
from redo_ledger.invariants import check_invariants
from redo_ledger.log import InMemoryEventLog
from redo_ledger.types import ManualClock


def make():
    log = InMemoryEventLog()
    engine = Engine(log, ManualClock())
    engine.open_account("a", 100)
    engine.open_account("b", 0)
    return engine, log


def done(engine, log):
    check_invariants(engine.get_state(), log.read_all())


def test_open_account():
    engine, log = make()
    assert engine.get_state().accounts["a"].balance_cents == 100
    done(engine, log)


def test_open_account_rules():
    engine, log = make()
    for args in [("a", 5), ("", 5), ("c", -1), ("c", 1.5), ("c", True)]:
        with pytest.raises(ValidationError):
            engine.open_account(*args)
    assert len(log.read_all()) == 2
    done(engine, log)


def test_start_transfer_rules():
    engine, log = make()
    bad = [
        ("w", "a", "b", 0),
        ("w", "a", "b", -5),
        ("w", "a", "b", 1.5),
        ("w", "a", "a", 10),
        ("w", "a", "nope", 10),
        ("w", "nope", "b", 10),
        ("", "a", "b", 10),
    ]
    for args in bad:
        with pytest.raises(ValidationError):
            engine.start_transfer(*args)
    assert len(log.read_all()) == 2
    done(engine, log)


def test_start_transfer_records_a_running_workflow():
    engine, log = make()
    wf = engine.start_transfer("w", "a", "b", 40)
    assert (wf.status, wf.amount_cents) == ("RUNNING", 40)
    done(engine, log)


def test_duplicate_workflow_id_appends_nothing():
    engine, log = make()
    first = engine.start_transfer("w", "a", "b", 40)
    n = len(log.read_all())
    again = engine.start_transfer("w", "a", "b", 999)
    assert again == first
    assert len(log.read_all()) == n
    done(engine, log)
