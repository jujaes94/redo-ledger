"""Command line: python -m redo_ledger <command> --log PATH ..."""

from __future__ import annotations

import argparse
import json
import sys

from .engine import Engine, ValidationError
from .log import FileEventLog
from .types import CorruptLogError


def _cents(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise ValidationError(f"amount must be a whole number of cents, got {text!r}") from None


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--log", required=True, metavar="PATH", help="event log file")
    parser = argparse.ArgumentParser(prog="redo_ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("open-account", parents=[common])
    p.add_argument("id")
    p.add_argument("amount_cents")
    p = sub.add_parser("transfer", parents=[common])
    p.add_argument("workflow_id")
    p.add_argument("source")
    p.add_argument("destination")
    p.add_argument("amount_cents")
    sub.add_parser("run", parents=[common], help="run all unfinished workflows")
    sub.add_parser("status", parents=[common])
    sub.add_parser("log", parents=[common])
    return parser


def _execute(args: argparse.Namespace) -> None:
    log = FileEventLog(args.log)
    engine = Engine(log)
    if args.command == "open-account":
        engine.open_account(args.id, _cents(args.amount_cents))
        print(f"opened account {args.id}")
    elif args.command == "transfer":
        wf = engine.start_transfer(
            args.workflow_id, args.source, args.destination, _cents(args.amount_cents)
        )
        print(f"workflow {wf.workflow_id}: {wf.status}")
    elif args.command == "run":
        before = [w for w in engine.get_state().workflows.values() if not w.finished]
        engine.run_all()
        print(f"ran {len(before)} workflow(s)")
    elif args.command == "status":
        state = engine.get_state()
        print("accounts:")
        for a in state.accounts.values():
            print(f"  {a.account_id}: balance={a.balance_cents} held={a.held_cents}")
        print("workflows:")
        for w in state.workflows.values():
            reason = f" ({w.reason})" if w.reason else ""
            print(f"  {w.workflow_id}: {w.status}{reason} {w.source}->{w.destination} {w.amount_cents}")
    elif args.command == "log":
        for e in log.read_all():
            data = json.dumps(e.data, sort_keys=True)
            print(f"{e.seq} {e.ts} {e.workflow_id or '-'} {e.type} {data}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        _execute(args)
    except (ValidationError, CorruptLogError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0
