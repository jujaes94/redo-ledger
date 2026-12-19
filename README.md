# Redo Ledger

A durable workflow engine for simulated money movements. Every fact about a
workflow is an event in an append-only log; after a stop, unfinished workflows
continue from the last confirmed step.

**Status: early skeleton (v0).** It was built with the help of an AI coding
assistant. All money is simulated.

## Not built yet

- Record checksums, group commit, torn-write repair and log recovery
- A simulated faulty disk or clock
- The deterministic fault simulator
- Timers, retries and backoff
- Workers and leases
- General saga compensation
- Detection of non-deterministic workflow code
- Any web page or timeline view
- Concurrency

## Tests

    pip install pytest
    pytest

## Usage

    python -m redo_ledger open-account alice 1000 --log ledger.jsonl
    python -m redo_ledger open-account bob 0 --log ledger.jsonl
    python -m redo_ledger transfer w1 alice bob 250 --log ledger.jsonl
    python -m redo_ledger run --log ledger.jsonl
    python -m redo_ledger status --log ledger.jsonl
    python -m redo_ledger log --log ledger.jsonl

Amounts are integer cents. The log file is the only storage. Run the commands
from a checkout with `PYTHONPATH=src`, or install the package with `pip install -e .`.
