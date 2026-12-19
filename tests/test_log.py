import pytest

from redo_ledger.log import FileEventLog, InMemoryEventLog
from redo_ledger.types import CorruptLogError


def both_logs(tmp_path):
    return [InMemoryEventLog(), FileEventLog(str(tmp_path / "shared.jsonl"))]


def add(log, wf, t="StepStarted"):
    return log.append(ts=1, workflow_id=wf, type=t, data={"k": 1})


def test_seq_starts_at_one_and_has_no_gaps(tmp_path):
    for log in both_logs(tmp_path):
        assert [add(log, None).seq, add(log, "a").seq, add(log, "b").seq] == [1, 2, 3]


def test_read_all_is_in_order_and_read_workflow_filters(tmp_path):
    for log in both_logs(tmp_path):
        add(log, "a")
        add(log, None)
        add(log, "b")
        add(log, "a")
        assert [e.seq for e in log.read_all()] == [1, 2, 3, 4]
        assert [e.seq for e in log.read_workflow("a")] == [1, 4]
        assert log.read_workflow("zzz") == []


def test_file_round_trip_and_seq_continues(tmp_path):
    path = str(tmp_path / "log.jsonl")
    first = FileEventLog(path)
    add(first, "a")
    add(first, None, "AccountOpened")
    again = FileEventLog(path)
    assert again.read_all() == first.read_all()
    assert add(again, "a").seq == 3
    assert [e.seq for e in FileEventLog(path).read_all()] == [1, 2, 3]


def test_corrupt_last_line_raises(tmp_path):
    path = tmp_path / "log.jsonl"
    log = FileEventLog(str(path))
    add(log, "a")
    with open(path, "a", encoding="utf-8") as f:
        f.write('{"seq": 2, "ts"')
    with pytest.raises(CorruptLogError):
        FileEventLog(str(path))
