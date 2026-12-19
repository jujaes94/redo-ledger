"""Append-only event logs."""

from __future__ import annotations

import json
import os
from typing import Any

from .types import CorruptLogError, Event


class EventLog:
    """Interface. The engine depends only on this."""

    def append(
        self, *, ts: int, workflow_id: str | None, type: str, data: dict[str, Any]
    ) -> Event:
        """Assign the next seq, store the event durably, return it."""
        raise NotImplementedError

    def read_all(self) -> list[Event]:
        raise NotImplementedError

    def read_workflow(self, workflow_id: str) -> list[Event]:
        raise NotImplementedError


class InMemoryEventLog(EventLog):
    def __init__(self) -> None:
        self._events: list[Event] = []

    def append(
        self, *, ts: int, workflow_id: str | None, type: str, data: dict[str, Any]
    ) -> Event:
        event = Event(len(self._events) + 1, ts, workflow_id, type, data)
        self._store(event)
        return event

    def _store(self, event: Event) -> None:
        self._events.append(event)

    def read_all(self) -> list[Event]:
        return list(self._events)

    def read_workflow(self, workflow_id: str) -> list[Event]:
        return [e for e in self._events if e.workflow_id == workflow_id]


class FileEventLog(InMemoryEventLog):
    """One JSON object per line. Every append is flushed and fsynced."""

    def __init__(self, path: str) -> None:
        super().__init__()
        self._path = path
        if os.path.exists(path):
            self._events = self._load()

    def _load(self) -> list[Event]:
        with open(self._path, encoding="utf-8", newline="") as f:
            lines = f.read().split("\n")
        if lines and lines[-1] == "":
            lines.pop()  # normal trailing newline
        events = []
        for n, line in enumerate(lines, start=1):
            try:
                events.append(Event.from_dict(json.loads(line)))
            except (ValueError, KeyError, TypeError) as exc:
                raise CorruptLogError(f"{self._path}: invalid record on line {n}") from exc
        return events

    def _store(self, event: Event) -> None:
        line = json.dumps(event.to_dict(), separators=(",", ":")) + "\n"
        with open(self._path, "a", encoding="utf-8", newline="") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())
        super()._store(event)  # only visible after it is durable
