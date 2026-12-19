"""Replay: rebuild all state from events. Pure function, no I/O.

Which event carries which money effect:
- AccountOpened:                       sets the opening balance.
- StepCompleted(reserve):              source.held += amount.
- StepCompleted(commit):               source.balance -= amount, source.held -= amount,
                                       destination.balance += amount.
- HoldReleased:                        account.held -= amount.
Everything else only changes workflow status or bookkeeping.
"""

from __future__ import annotations

from typing import Iterable

from .types import (
    ACCOUNT_OPENED,
    COMPLETED,
    FAILED,
    HOLD_RELEASED,
    STEP_COMMIT,
    STEP_COMPLETED,
    STEP_FAILED,
    STEP_RESERVE,
    STEP_STARTED,
    WORKFLOW_COMPLETED,
    WORKFLOW_FAILED,
    WORKFLOW_STARTED,
    Account,
    Event,
    State,
    Workflow,
)


def fold(events: Iterable[Event]) -> State:
    state = State()
    for e in events:
        _apply(state, e)
    return state


def _apply(state: State, e: Event) -> None:
    d = e.data
    if e.type == ACCOUNT_OPENED:
        state.accounts[d["account_id"]] = Account(d["account_id"], d["balance_cents"])
        return

    if e.type == WORKFLOW_STARTED:
        state.workflows[e.workflow_id] = Workflow(
            e.workflow_id, d["source"], d["destination"], d["amount_cents"]
        )
        return

    wf = state.workflows.get(e.workflow_id)
    if wf is None:
        raise ValueError(f"event {e.seq}: unknown workflow {e.workflow_id!r}")
    if wf.finished:
        raise ValueError(f"event {e.seq}: workflow {wf.workflow_id!r} is already finished")

    if e.type == STEP_STARTED:
        pass
    elif e.type == STEP_COMPLETED:
        wf.completed_steps.append(d["step"])
        src = state.accounts[d["source"]]
        if d["step"] == STEP_RESERVE:
            src.held_cents += d["amount_cents"]
            wf.reserved = True
        elif d["step"] == STEP_COMMIT:
            src.balance_cents -= d["amount_cents"]
            src.held_cents -= d["amount_cents"]
            state.accounts[d["destination"]].balance_cents += d["amount_cents"]
            wf.committed = True
    elif e.type == STEP_FAILED:
        wf.failed_reason = d["reason"]
    elif e.type == HOLD_RELEASED:
        state.accounts[d["account_id"]].held_cents -= d["amount_cents"]
        wf.released = True
    elif e.type == WORKFLOW_COMPLETED:
        wf.status = COMPLETED
    elif e.type == WORKFLOW_FAILED:
        wf.status = FAILED
        wf.reason = d["reason"]
    else:
        raise ValueError(f"event {e.seq}: unknown type {e.type!r}")
