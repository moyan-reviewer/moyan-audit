"""Live monitoring: a human watching the run, in the terminal.

The monitor mirrors every audit event to the console as it happens
(current step, tool calls, guardrail decisions, cost counters) and
keeps a running tally. It is deliberately boring: supervision you
have to go looking for is supervision that arrives too late.
"""

from __future__ import annotations

import sys
from collections import Counter


class Monitor:
    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.counts: Counter = Counter()
        self.current_item: str | None = None

    def emit(self, event: str, **fields) -> None:
        self.counts[event] += 1
        if event == "task_received":
            self.current_item = fields.get("item_id")
        detail = " ".join(f"{k}={v}" for k, v in fields.items())
        line = f"[monitor] {event}" + (f" {detail}" if detail else "")
        print(line, file=self.stream, flush=True)

    def summary(self) -> dict:
        return dict(self.counts)
