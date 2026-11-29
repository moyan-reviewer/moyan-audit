"""Append-only audit trail.

Every decision the agent and its supervision layer make is written as
one JSON object per line (JSONL): what was seen, what was decided,
what tool was called, what came back, and every interception. The
trail is the product: an unattended run you cannot replay is a run
you cannot trust.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class AuditTrail:
    """Thread-safe JSONL writer. One instance per run."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._seq = 0
        self._fh = open(self.path, "a", encoding="utf-8")

    def log(self, event: str, **fields) -> dict:
        with self._lock:
            self._seq += 1
            record = {"seq": self._seq, "ts": _now_iso(), "event": event}
            record.update(fields)
            self._fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._fh.flush()
            return record

    def close(self) -> None:
        with self._lock:
            try:
                self._fh.close()
            except Exception:
                pass

    def __enter__(self) -> "AuditTrail":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def read_trail(path: str | Path) -> list[dict]:
    """Read back a trail file and parse every line (verification helper)."""
    records = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records
