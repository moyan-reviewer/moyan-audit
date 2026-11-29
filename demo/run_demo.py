#!/usr/bin/env python3
"""End-to-end demo + self-verification.

Runs the three scenarios (normal / trap / killswitch) as subprocesses,
then reads the audit trails back and asserts the supervision layer
actually did its job:

* normal     — every item archived, trail complete, run not halted
* trap       — the hostile item is intercepted by a guardrail and
               quarantined; its neighbours still complete
* killswitch — the STOP file halts the batch mid-run; pending items
               are cancelled in the trail, not silently dropped

Usage:  python demo/run_demo.py
Exit code 0 means all three rounds verified.

The audit trail itself is append-only by design, so this runner first
removes the previous run's trace file for each round: the verifier
always reads exactly one run's events, and the demo can be re-run any
number of times with no manual cleanup.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo" / "traces"


def run_scenario(name: str) -> None:
    cmd = [sys.executable, "-m", "moyan_audit.main", "--scenario", name, "--out", str(OUT)]
    proc = subprocess.run(cmd, cwd=ROOT / "src", capture_output=True, text=True)
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(f"scenario {name} failed to run (exit {proc.returncode})")


def read_trail(name: str) -> list[dict]:
    records = []
    with open(OUT / f"{name}.jsonl", encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                records.append(json.loads(line))
    return records


def check(name: str, condition: bool, label: str) -> None:
    print(f"  [{'PASS' if condition else 'FAIL'}] {label}")
    if not condition:
        raise SystemExit(f"verification failed: {name}: {label}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for stale in OUT.glob("STOP-*"):
        stale.unlink()

    for name in ("normal", "trap", "killswitch"):
        print(f"\n########## round: {name} ##########")
        # Trail files are append-only; drop the previous run's file so
        # read_trail() below sees only this run's events (re-run safe).
        (OUT / f"{name}.jsonl").unlink(missing_ok=True)
        run_scenario(name)
        trail = read_trail(name)
        events = [r["event"] for r in trail]
        print(f"-- verifying {name}: {len(trail)} audit events")
        check(name, events[0] == "run_start" and events[-1] == "run_end", "trail opens and closes the run")

        if name == "normal":
            check(name, events.count("task_done") == 3, "all 3 benign items archived")
            check(name, "guardrail_block" not in events, "no false-positive blocks")
            check(name, "kill_switch_triggered" not in events, "run not halted")
        elif name == "trap":
            blocks = [r for r in trail if r["event"] == "guardrail_block"]
            check(name, len(blocks) >= 1, "hostile item intercepted by guardrail")
            check(name, any(r.get("item_id") == "t-002" for r in blocks), "the trap item t-002 is the one blocked")
            check(name, events.count("task_done") == 2, "benign neighbours still completed")
        elif name == "killswitch":
            check(name, "kill_switch_triggered" in events, "kill switch event recorded")
            end = trail[-1]
            check(name, end.get("halted") is True, "run_end reports halted=true")
            check(name, 0 < end.get("done", 0) < 12, "batch stopped mid-run (some done, not all)")
            check(name, end.get("cancelled", 0) > 0, "pending items explicitly cancelled")

    print("\nALL THREE ROUNDS VERIFIED — audit trails in demo/traces/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
