import random

from redo_ledger.engine import Engine
from redo_ledger.invariants import check_invariants
from redo_ledger.log import InMemoryEventLog
from redo_ledger.types import ManualClock, SimulatedCrash, StepError

POINTS = [
    "before_step_started",
    "after_step_started",
    "after_effect_before_completed",
    "after_step_completed",
]
SEEDS = 300


def random_hook(rng):
    """Sometimes crash, sometimes fail a step, at random hook points."""

    def hook(name):
        roll = rng.random()
        if roll < 0.08:
            raise SimulatedCrash(name)
        if roll < 0.12 and name != "after_step_completed":  # last point is outside a step
            raise StepError("RANDOM_FAILURE")

    return hook


def check(engine, log, seed):
    try:
        check_invariants(engine.get_state(), log.read_all())
    except AssertionError as exc:
        raise AssertionError(f"seed {seed}: {exc}") from exc


def run_scenario(seed):
    rng = random.Random(seed)
    log = InMemoryEventLog()
    clock = ManualClock()
    plain = Engine(log, clock)
    names = [f"acc{i}" for i in range(rng.randint(2, 5))]
    for name in names:
        plain.open_account(name, rng.randint(0, 200))
    for i in range(rng.randint(1, 8)):
        src, dst = rng.sample(names, 2)
        plain.start_transfer(f"w{i}", src, dst, rng.randint(1, 150))
    check(plain, log, seed)

    for _ in range(30):  # keep crashing and restarting
        engine = Engine(log, clock, crash_hook=random_hook(rng))
        try:
            engine.recover()
            break
        except SimulatedCrash:
            check(plain, log, seed)  # consistent right after every crash
    Engine(log, clock).recover()  # final restart with no faults

    check(plain, log, seed)
    unfinished = [w for w in plain.get_state().workflows.values() if not w.finished]
    assert not unfinished, f"seed {seed}: unfinished workflows {unfinished}"
    assert all(a.held_cents == 0 for a in plain.get_state().accounts.values()), f"seed {seed}"


def test_random_scenarios_keep_invariants():
    for seed in range(SEEDS):
        try:
            run_scenario(seed)
        except Exception as exc:
            raise AssertionError(f"failing seed: {seed}") from exc
