from redo_ledger.types import (
    EVENT_TYPES,
    CounterIdGenerator,
    Event,
    ManualClock,
)


def test_every_event_type_builds_and_round_trips():
    for i, t in enumerate(EVENT_TYPES, start=1):
        e = Event(seq=i, ts=10, workflow_id=None if i == 1 else "w1", type=t, data={"x": i})
        assert Event.from_dict(e.to_dict()) == e


def test_manual_clock_is_fixed_until_advanced():
    c = ManualClock(5)
    assert c.now() == 5
    assert c.now() == 5
    c.advance(10)
    assert c.now() == 15


def test_counter_id_generator_counts():
    g = CounterIdGenerator("t-")
    assert [g.next_id(), g.next_id()] == ["t-1", "t-2"]
