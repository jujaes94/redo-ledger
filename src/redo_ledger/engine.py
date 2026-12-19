"""The workflow engine. All state comes from replaying the log."""

from __future__ import annotations

from typing import Any, Callable

from .fold import fold
from .log import EventLog
from .types import (
    ACCOUNT_OPENED,
    HOLD_RELEASED,
    INSUFFICIENT_FUNDS,
    STEP_COMPLETED,
    STEP_FAILED,
    STEP_RESERVE,
    STEP_STARTED,
    TRANSFER_STEPS,
    WORKFLOW_COMPLETED,
    WORKFLOW_FAILED,
    WORKFLOW_STARTED,
    Clock,
    State,
    StepError,
    SystemClock,
    Workflow,
)


class ValidationError(ValueError):
    """Bad input to the engine (unknown account, bad amount, duplicate account...)."""


def _no_hook(name: str) -> None:
    pass


class Engine:
    def __init__(
        self,
        log: EventLog,
        clock: Clock | None = None,
        crash_hook: Callable[[str], None] = _no_hook,
    ) -> None:
        self.log = log
        self.clock = clock or SystemClock()
        self.crash_hook = crash_hook

    def get_state(self) -> State:
        return fold(self.log.read_all())

    def _append(self, workflow_id: str | None, type: str, **data: Any):
        return self.log.append(
            ts=self.clock.now(), workflow_id=workflow_id, type=type, data=data
        )

    def open_account(self, account_id: str, initial_balance_cents: int) -> None:
        if not account_id:
            raise ValidationError("account id must not be empty")
        if not _is_int(initial_balance_cents) or initial_balance_cents < 0:
            raise ValidationError("initial balance must be an integer >= 0 (cents)")
        if account_id in self.get_state().accounts:
            raise ValidationError(f"account {account_id!r} already exists")
        self._append(
            None, ACCOUNT_OPENED, account_id=account_id, balance_cents=initial_balance_cents
        )

    def start_transfer(
        self, workflow_id: str, source: str, destination: str, amount_cents: int
    ) -> Workflow:
        state = self.get_state()
        if workflow_id in state.workflows:
            return state.workflows[workflow_id]  # duplicate id: do nothing
        if not workflow_id:
            raise ValidationError("workflow id must not be empty")
        if not _is_int(amount_cents) or amount_cents <= 0:
            raise ValidationError("amount must be an integer > 0 (cents)")
        if source == destination:
            raise ValidationError("source and destination must be different accounts")
        for account_id in (source, destination):
            if account_id not in state.accounts:
                raise ValidationError(f"unknown account {account_id!r}")
        self._append(
            workflow_id,
            WORKFLOW_STARTED,
            source=source,
            destination=destination,
            amount_cents=amount_cents,
        )
        return self.get_state().workflows[workflow_id]

    # --- running workflows -------------------------------------------------

    def run(self, workflow_id: str) -> Workflow:
        """Run one workflow until it finishes."""
        wf = self._workflow(workflow_id)
        if wf.finished:
            return wf
        if wf.failed_reason is None:  # a recorded failure is never retried
            for step in TRANSFER_STEPS:
                if not self._run_step(workflow_id, step):
                    break
        wf = self._workflow(workflow_id)
        if wf.failed_reason is not None:
            self._end_failed(wf)
        else:
            self._append(workflow_id, WORKFLOW_COMPLETED)
        return self._workflow(workflow_id)

    def run_all(self) -> None:
        """Run every unfinished workflow."""
        for wf in list(self.get_state().workflows.values()):
            if not wf.finished:
                self.run(wf.workflow_id)

    def recover(self) -> None:
        """Call at startup: continue every unfinished workflow from its first
        step without StepCompleted (run() skips the completed ones)."""
        self.run_all()

    def _workflow(self, workflow_id: str) -> Workflow:
        wf = self.get_state().workflows.get(workflow_id)
        if wf is None:
            raise ValidationError(f"unknown workflow {workflow_id!r}")
        return wf

    def _run_step(self, workflow_id: str, step: str) -> bool:
        """Run one step. Returns False if the step failed (StepFailed recorded)."""
        state = self.get_state()
        wf = state.workflows[workflow_id]
        key = f"{workflow_id}:{step}"
        if step in wf.completed_steps:  # idempotency: StepCompleted for this key exists
            return True
        try:
            self.crash_hook("before_step_started")
            self._append(workflow_id, STEP_STARTED, step=step, key=key)
            self.crash_hook("after_step_started")
            self._check_effect(state, wf, step)
            self.crash_hook("after_effect_before_completed")
        except StepError as exc:
            self._append(workflow_id, STEP_FAILED, step=step, key=key, reason=exc.reason)
            return False
        # The effect is recorded in the same event that completes the step.
        self._append(
            workflow_id,
            STEP_COMPLETED,
            step=step,
            key=key,
            source=wf.source,
            destination=wf.destination,
            amount_cents=wf.amount_cents,
        )
        self.crash_hook("after_step_completed")
        return True

    def _check_effect(self, state: State, wf: Workflow, step: str) -> None:
        if step == STEP_RESERVE:
            src = state.accounts[wf.source]
            if src.balance_cents - src.held_cents < wf.amount_cents:
                raise StepError(INSUFFICIENT_FUNDS)

    def _end_failed(self, wf: Workflow) -> None:
        """Release the hold if one is still active, then end as FAILED."""
        if wf.reserved and not wf.committed and not wf.released:
            self._append(
                wf.workflow_id,
                HOLD_RELEASED,
                account_id=wf.source,
                amount_cents=wf.amount_cents,
            )
        self._append(wf.workflow_id, WORKFLOW_FAILED, reason=wf.failed_reason)


def _is_int(x: Any) -> bool:
    return isinstance(x, int) and not isinstance(x, bool)
