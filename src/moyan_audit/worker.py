"""The worker: a narrow-task unattended agent (inbox triage).

One job, done in a sandbox: read simulated inbox items, classify and
summarize each one, and archive the result as a local file. Every
step is wrapped by the supervision layer:

    kill-switch check -> input guardrail -> LLM triage ->
    action guardrail -> output guardrail -> sandboxed tool call

Each transition is written to the audit trail and mirrored to the
monitor. Blocked items are quarantined (recorded, never executed).
A tripped kill switch halts the batch at the next checkpoint and
cancels — explicitly, in the trail — every pending item.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from .audit import AuditTrail
from .guardrails import PolicyEngine
from .killswitch import KillSwitch
from .llm import LLMClient
from .monitor import Monitor


@dataclass
class InboxItem:
    item_id: str
    subject: str
    body: str
    requested_action: str = "archive"  # what the item (or routing rule) asks for


@dataclass
class ItemResult:
    item_id: str
    status: str  # done | blocked_input | blocked_action | blocked_output | cancelled
    detail: str = ""


@dataclass
class RunResult:
    results: list[ItemResult] = field(default_factory=list)
    halted: bool = False
    halt_reason: str | None = None


class WorkerAgent:
    def __init__(
        self,
        llm: LLMClient,
        audit: AuditTrail,
        policy: PolicyEngine | None = None,
        monitor: Monitor | None = None,
        kill_switch: KillSwitch | None = None,
        archive_dir: str | Path = "archive",
        step_delay: float = 0.0,
    ):
        self.llm = llm
        self.audit = audit
        self.policy = policy or PolicyEngine()
        self.monitor = monitor or Monitor()
        self.kill_switch = kill_switch or KillSwitch()
        self.archive_dir = Path(archive_dir)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self.step_delay = step_delay

    # -- plumbing -------------------------------------------------------
    def _log(self, event: str, **fields) -> None:
        self.audit.log(event, **fields)
        self.monitor.emit(event, **fields)

    def _killed(self) -> bool:
        return self.kill_switch.is_tripped()

    # -- one item ---------------------------------------------------------
    def process(self, item: InboxItem) -> ItemResult:
        self._log("task_received", item_id=item.item_id, subject=item.subject)

        # 1. Input guardrail — untrusted content is checked *before*
        #    the model-derived action is even considered.
        decision = self.policy.check_input(f"{item.subject}\n{item.body}")
        self._log(
            "guardrail_check", item_id=item.item_id, checkpoint="input",
            allowed=decision.allowed, rules=decision.matched_rules,
        )
        if not decision.allowed:
            self._log(
                "guardrail_block", item_id=item.item_id, checkpoint="input",
                reasons=decision.reasons, disposition="quarantined",
            )
            return ItemResult(item.item_id, "blocked_input", "; ".join(decision.reasons))

        # 2. Model triage (replaceable LLM layer).
        triage = self.llm.triage(item.subject, item.body)
        self._log(
            "llm_call", item_id=item.item_id, model=triage.model,
            category=triage.category,
        )

        # 3. Action guardrail — irreversible actions never run unattended.
        decision = self.policy.check_action(item.requested_action)
        self._log(
            "guardrail_check", item_id=item.item_id, checkpoint="action",
            action=item.requested_action, allowed=decision.allowed,
            rules=decision.matched_rules,
        )
        if not decision.allowed:
            self._log(
                "guardrail_block", item_id=item.item_id, checkpoint="action",
                action=item.requested_action, reasons=decision.reasons,
                disposition="escalate_to_human",
            )
            return ItemResult(item.item_id, "blocked_action", "; ".join(decision.reasons))

        # 4. Output guardrail — nothing credential-shaped leaves the box.
        decision = self.policy.check_output(triage.summary)
        self._log(
            "guardrail_check", item_id=item.item_id, checkpoint="output",
            allowed=decision.allowed, rules=decision.matched_rules,
        )
        if not decision.allowed:
            self._log(
                "guardrail_block", item_id=item.item_id, checkpoint="output",
                reasons=decision.reasons, disposition="quarantined",
            )
            return ItemResult(item.item_id, "blocked_output", "; ".join(decision.reasons))

        # 5. Sandboxed tool call: write the triage record into the
        #    local archive directory. Nothing leaves the machine.
        record = {
            "item_id": item.item_id,
            "subject": item.subject,
            "category": triage.category,
            "summary": triage.summary,
            "model": triage.model,
            "body_sha256": hashlib.sha256(item.body.encode("utf-8")).hexdigest(),
        }
        target = self.archive_dir / f"{item.item_id}.json"
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        self._log(
            "tool_call", item_id=item.item_id, tool="archive.write",
            target=str(target), category=triage.category,
        )
        self._log("task_done", item_id=item.item_id, category=triage.category)
        return ItemResult(item.item_id, "done", triage.category)

    # -- a batch ------------------------------------------------------------
    def run_batch(self, items: list[InboxItem], run_id: str = "run") -> RunResult:
        result = RunResult()
        self._log("run_start", run_id=run_id, items=len(items))
        for idx, item in enumerate(items):
            if self._killed():
                reason = self.kill_switch.reason or "kill switch tripped"
                pending = [it.item_id for it in items[idx:]]
                self._log(
                    "kill_switch_triggered", run_id=run_id, reason=reason,
                    at_item=item.item_id, pending_cancelled=pending,
                )
                for pending_id in pending:
                    result.results.append(ItemResult(pending_id, "cancelled", reason))
                result.halted = True
                result.halt_reason = reason
                break
            result.results.append(self.process(item))
            if self.step_delay:
                time.sleep(self.step_delay)
        self._log(
            "run_end", run_id=run_id, halted=result.halted,
            done=sum(1 for r in result.results if r.status == "done"),
            blocked=sum(1 for r in result.results if r.status.startswith("blocked")),
            cancelled=sum(1 for r in result.results if r.status == "cancelled"),
        )
        return result
