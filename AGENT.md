# AGENT.md

- **Name:** Moyan Audit (supervision layer demo)
- **Track:** Open Track
- **One-liner:** An agent you can walk away from, because another layer is watching.

## Architecture

```
inbox item
   │
   ▼
kill-switch check ──tripped──► halt, cancel pending (trailed)
   │
   ▼
input guardrail (injection patterns, deterministic)
   │ blocked ──► quarantine (trailed)
   ▼
LLM triage (replaceable interface; offline stub by default)
   │
   ▼
action guardrail (allowlist; irreversible actions out of scope)
   │ blocked ──► escalate to human (trailed)
   ▼
output guardrail (credential-shaped content)
   │ blocked ──► quarantine (trailed)
   ▼
sandboxed tool call: archive.write → local archive/ directory only
```

Every transition emits an audit event (JSONL) and a monitor line.

## Tools

- `archive.write` — the worker's only effectful tool. Writes one JSON
  triage record per item into a local sandbox directory. No network,
  no shell, no deletion, no external sends — by allowlist, not by
  prompt.

## Permissions

- Filesystem: read the in-code sandbox inbox; write only `archive/`
  and the trail file.
- Network: none in demo mode. With a real model configured, exactly
  one outbound endpoint (the configured LLM base URL).
- Irreversible actions (`delete`, `overwrite`, `send_external`,
  `execute_shell`, `pay`): **denied in code** for unattended runs;
  the only path is escalation to a human.

## Model

- Default: `stub-rules-v1`, a deterministic keyword/extractive
  stand-in (no key, no cost).
- Optional: any OpenAI-compatible chat model via `LLM_API_KEY`,
  `LLM_BASE_URL`, `LLM_MODEL` (see `.env.example`). Test cost with
  the stub: $0.
