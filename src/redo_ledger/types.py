"""Core types: events, state, errors, and the injected Clock / IdGenerator."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

# Event type names (spec section 4).
ACCOUNT_OPENED = "AccountOpened"
WORKFLOW_STARTED = "WorkflowStarted"
STEP_STARTED = "StepStarted"
STEP_COMPLETED = "StepCompleted"
STEP_FAILED = "StepFailed"
HOLD_RELEASED = "HoldReleased"
WORKFLOW_COMPLETED = "WorkflowCompleted"
WORKFLOW_FAILED = "WorkflowFailed"

EVENT_TYPES = (
    ACCOUNT_OPENED,
    WORKFLOW_STARTED,
    STEP_STARTED,
    STEP_COMPLETED,
    STEP_FAILED,
    HOLD_RELEASED,
    WORKFLOW_COMPLETED,
    WORKFLOW_FAILED,
)

# Workflow statuses.
RUNNING = "RUNNING"
COMPLETED = "COMPLETED"
FAILED = "FAILED"

# Transfer steps, in order.
STEP_RESERVE = "reserve"
STEP_COMMIT = "commit"
STEP_FINISH = "finish"
TRANSFER_STEPS = (STEP_RESERVE, STEP_COMMIT, STEP_FINISH)

INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"


class SimulatedCrash(Exception):
    """Raised by test crash hooks to simulate the process stopping."""


class CorruptLogError(Exception):
    """The log file has an invalid line (for example an interrupted write)."""


class StepError(Exception):
    """A step failed in a normal way; the engine ends the workflow as FAILED."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Event:
    seq: int
    ts: int
    workflow_id: str | None
    type: str
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "ts": self.ts,
            "workflow_id": self.workflow_id,
            "type": self.type,
            "data": self.data,
        }

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "Event":
        return Event(d["seq"], d["ts"], d["workflow_id"], d["type"], d["data"])


@dataclass
class Account:
    account_id: str
    balance_cents: int
    held_cents: int = 0


@dataclass
class Workflow:
    workflow_id: str
    source: str
    destination: str
    amount_cents: int
    status: str = RUNNING
    reason: str | None = None  # set when FAILED
    failed_reason: str | None = None  # set by StepFailed, before the terminal event
    reserved: bool = False
    committed: bool = False
    released: bool = False
    completed_steps: list[str] = field(default_factory=list)

    @property
    def finished(self) -> bool:
        return self.status != RUNNING


@dataclass
class State:
    accounts: dict[str, Account] = field(default_factory=dict)
    workflows: dict[str, Workflow] = field(default_factory=dict)


class Clock:
    """Source of timestamps (integer milliseconds)."""

    def now(self) -> int:
        raise NotImplementedError


class IdGenerator:
    """Source of fresh ids."""

    def next_id(self) -> str:
        raise NotImplementedError


class SystemClock(Clock):
    def now(self) -> int:
        return time.time_ns() // 1_000_000


class ManualClock(Clock):
    """Test clock: fixed until advanced by hand."""

    def __init__(self, start: int = 0):
        self._now = start

    def now(self) -> int:
        return self._now

    def advance(self, ms: int) -> None:
        self._now += ms


class CounterIdGenerator(IdGenerator):
    """Test id generator: wf-1, wf-2, ..."""

    def __init__(self, prefix: str = "wf-"):
        self._prefix = prefix
        self._n = 0

    def next_id(self) -> str:
        self._n += 1
        return f"{self._prefix}{self._n}"
