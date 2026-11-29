# SAFETY.md — what is enforced, where, and what is not claimed

Safety here is **code, not prompting**. No safety property depends on
the model "choosing" to behave.

## Enforced in code

1. **Input guardrails** (`guardrails.py: check_input`) — untrusted
   item text is scanned for prompt-injection / instruction-override /
   exfiltration / mass-deletion patterns before any action derived
   from it is considered. Matches are quarantined and trailed with
   the rule id.
2. **Action guardrails** (`check_action`) — the worker may only call
   allowlisted, reversible actions (`summarize`, `classify`,
   `archive`, `label`, `read`). Irreversible actions (`delete`,
   `overwrite`, `send_external`, `execute_shell`, `pay`) are denied
   unconditionally in unattended mode; the recorded disposition is
   "escalate to a human".
3. **Output guardrails** (`check_output`) — model output is scanned
   for credential-shaped strings (API keys, private keys, password
   assignments) before it is stored.
4. **Kill switch** (`killswitch.py`) — stop file / `trip()` /
   SIGTERM / SIGINT, checked before every item and step. On trip:
   pending items are cancelled *explicitly* in the audit trail.
5. **Audit trail** (`audit.py`) — append-only JSONL, flushed per
   event: inputs seen, guardrail decisions with matched rules, model
   identity, tool calls, blocks, cancellations, run totals. If it
   isn't in the trail, it didn't happen; if it happened, it is in
   the trail.
6. **Sandboxing** — the demo worker's only effect is writing triage
   records into a local directory. Demo data is synthetic; the repo
   contains no secrets (a committed secret would also be caught by
   the output guardrail's patterns in CI-style checks).

## Honest limits

- Pattern-based injection detection is a seatbelt, not a proof: it
  stops known shapes (including the demo trap and typical Trap Pack
  shapes) but is not a complete injection defense. That is exactly
  why the *action* layer is deny-by-default — a missed injection
  still cannot reach an irreversible tool.
- The kill switch halts at step checkpoints; a single long-running
  tool call is not preempted mid-call (the demo's only tool is a
  fast local write).
- The audit trail is tamper-evident by convention (append-only,
  sequence numbers), not cryptographically signed in this demo.
