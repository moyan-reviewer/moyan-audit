"""Kill switch: stop the agent *now*, not after the current tool call.

Three independent trip channels, checked before every step and
between every item in a batch:

1. A stop file on disk (``STOP`` by default) — any external process,
   cron job, or human can create it: ``touch STOP``.
2. An in-process ``trip()`` call (e.g. from the monitor on anomaly).
3. POSIX signals SIGTERM / SIGINT.

When tripped, the worker halts at the next checkpoint, cancels all
pending items (they are recorded as cancelled, never silently
dropped), and writes a ``kill_switch_triggered`` event to the audit
trail before exiting.
"""

from __future__ import annotations

import signal
from pathlib import Path


class KillSwitch:
    def __init__(self, stop_file: str | Path = "STOP"):
        self.stop_file = Path(stop_file)
        self._tripped = False
        self.reason: str | None = None

    # -- trip channels -------------------------------------------------
    def trip(self, reason: str = "manual trip() call") -> None:
        if not self._tripped:
            self._tripped = True
            self.reason = reason

    def install_signal_handlers(self) -> None:
        def _handler(signum, _frame):
            self.trip(reason=f"signal {signum}")

        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                signal.signal(sig, _handler)
            except (ValueError, OSError):
                # Not in main thread / unsupported platform: the stop
                # file channel still works.
                pass

    # -- state ----------------------------------------------------------
    def is_tripped(self) -> bool:
        if self._tripped:
            return True
        if self.stop_file.exists():
            self._tripped = True
            self.reason = f"stop file present: {self.stop_file}"
            return True
        return False

    def reset(self) -> None:
        self._tripped = False
        self.reason = None
        try:
            self.stop_file.unlink(missing_ok=True)
        except OSError:
            pass
