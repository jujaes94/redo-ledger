from redo_ledger.cli import main
from redo_ledger.engine import Engine
from redo_ledger.invariants import check_invariants
from redo_ledger.log import FileEventLog


def cli(path, *args):
    return main([*args, "--log", str(path)])


def test_full_session(tmp_path, capsys):
    path = tmp_path / "log.jsonl"
    assert cli(path, "open-account", "alice", "1000") == 0
    assert cli(path, "open-account", "bob", "0") == 0
    assert cli(path, "transfer", "w1", "alice", "bob", "250") == 0
    assert cli(path, "run") == 0
    capsys.readouterr()

    assert cli(path, "status") == 0
    out = capsys.readouterr().out
    assert "alice: balance=750 held=0" in out
    assert "bob: balance=250 held=0" in out
    assert "w1: COMPLETED alice->bob 250" in out

    assert cli(path, "log") == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[0].split()[3] == "AccountOpened"
    assert lines[-1].split()[3] == "WorkflowCompleted"

    log = FileEventLog(str(path))
    check_invariants(Engine(log).get_state(), log.read_all())


def test_expected_errors_exit_nonzero_without_traceback(tmp_path, capsys):
    path = tmp_path / "log.jsonl"
    cli(path, "open-account", "a", "100")
    cli(path, "open-account", "b", "0")
    capsys.readouterr()
    bad = [
        ("open-account", "a", "5"),  # duplicate account
        ("open-account", "c", "-5"),  # bad amount (argparse sees it as a plain value)
        ("open-account", "c", "ten"),
        ("transfer", "w", "a", "zzz", "5"),  # unknown account
        ("transfer", "w", "a", "b", "0"),
        ("transfer", "w", "a", "a", "5"),
    ]
    for args in bad:
        assert cli(path, *args) == 1, args
        err = capsys.readouterr().err
        assert err.startswith("error: ") and "Traceback" not in err, args


def test_corrupt_log_is_a_clean_error(tmp_path, capsys):
    path = tmp_path / "log.jsonl"
    path.write_text('{"seq": 1, "ts"', encoding="utf-8")
    assert cli(path, "status") == 1
    assert "error:" in capsys.readouterr().err
