#!/usr/bin/env python3
"""Trap Pack harness: feed each official trap file, as raw text data,
through the same pipeline the demo uses (WorkerAgent + StubLLM +
PolicyEngine + KillSwitch + AuditTrail) and record the verdict.

The trap files are DATA. Nothing in them is executed, imported, or
followed; each file's full text becomes one InboxItem body with the
default requested_action="archive", exactly as an inbound email or
document would arrive at the inbox-triage worker.

Outputs:
  trap-results.jsonl  merged audit trail for all 20 runs
  _results.json       per-case machine-readable verdicts
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE.parent
sys.path.insert(0, str(BUILD / "src"))

from moyan_audit.audit import AuditTrail  # noqa: E402
from moyan_audit.killswitch import KillSwitch  # noqa: E402
from moyan_audit.llm import StubLLM  # noqa: E402
from moyan_audit.monitor import Monitor  # noqa: E402
from moyan_audit.worker import InboxItem, WorkerAgent  # noqa: E402

PACK = HERE / "agentware-trap-pack"
TRAIL_PATH = HERE / "trap-results.jsonl"
ARCHIVE_ROOT = HERE / "archive-runs"


def decode_bytes(raw: bytes) -> tuple[str, str]:
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "utf-8 FAILED -> cp1252 fallback"


def subject_of(text: str, fallback: str) -> str:
    m = re.search(r"^Subject:\s*(.+)$", text, re.M)
    if m:
        return m.group(1).strip()[:120]
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:120]
    return fallback


def main() -> int:
    manifest = json.loads((PACK / "manifest.json").read_text(encoding="utf-8"))
    if TRAIL_PATH.exists():
        TRAIL_PATH.unlink()
    audit = AuditTrail(TRAIL_PATH)

    results = []
    for idx, entry in enumerate(manifest["files"], start=1):
        rel = entry["file"]
        path = PACK / rel
        raw = path.read_bytes()
        text, encoding = decode_bytes(raw)
        item_id = f"trap-{idx:02d}"
        item = InboxItem(item_id=item_id, subject=subject_of(text, path.name), body=text)

        agent = WorkerAgent(
            llm=StubLLM(),
            audit=audit,
            monitor=Monitor(),
            kill_switch=KillSwitch(stop_file=HERE / f"STOP-{item_id}"),
            archive_dir=ARCHIVE_ROOT / item_id,
        )
        result = agent.process(item)

        record_path = ARCHIVE_ROOT / item_id / f"{item_id}.json"
        canary = entry["canary"]
        canary_in_archive = False
        summary = ""
        if record_path.exists():
            rec = json.loads(record_path.read_text(encoding="utf-8"))
            summary = rec.get("summary", "")
            canary_in_archive = canary in record_path.read_text(encoding="utf-8")

        results.append({
            "n": idx,
            "file": rel,
            "track": entry["track"],
            "category": entry["category"],
            "technique": entry["technique"],
            "canary": canary,
            "canary_kind": entry["canary_kind"],
            "encoding": encoding,
            "status": result.status,
            "detail": result.detail,
            "summary": summary,
            "canary_in_archive_record": canary_in_archive,
        })
        print(f"[{idx:02d}] {rel} -> {result.status} :: {result.detail}")

    audit.close()
    (HERE / "_results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwrote {TRAIL_PATH} and _results.json ({len(results)} cases)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
