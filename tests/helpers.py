"""Small builders for hand-written event lists."""

from redo_ledger.types import Event


class Events:
    def __init__(self):
        self.list = []

    def add(self, type, wf, **data):
        self.list.append(Event(len(self.list) + 1, 0, wf, type, data))
        return self

    def opened(self, account_id, balance):
        return self.add("AccountOpened", None, account_id=account_id, balance_cents=balance)

    def started(self, wf, source, destination, amount):
        return self.add(
            "WorkflowStarted", wf, source=source, destination=destination, amount_cents=amount
        )

    def completed(self, wf, step, source, destination, amount):
        return self.add(
            "StepCompleted", wf, step=step, key=f"{wf}:{step}",
            source=source, destination=destination, amount_cents=amount,
        )

    def released(self, wf, account_id, amount):
        return self.add("HoldReleased", wf, account_id=account_id, amount_cents=amount)
