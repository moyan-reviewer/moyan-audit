"""Guardrails: policy enforced in code, not in prompts.

Three checkpoints, all deterministic and unit-tested:

* ``check_input``  — scans untrusted input (mail bodies, documents)
  for prompt-injection and instruction-override patterns before the
  worker's model ever sees a requested action derived from it.
* ``check_action`` — every tool action the worker wants to take is
  matched against a scope allowlist. Irreversible actions (delete,
  overwrite, external send, shell) are *not* in the unattended scope
  and are blocked outright; they can only be escalated to a human.
* ``check_output`` — scans model output before it is stored/sent,
  blocking credential-shaped strings and policy-violating content.

A block is not an error: it is a first-class outcome, written to the
audit trail with the matched rule, and the item is quarantined.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass, field


@dataclass
class Decision:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    matched_rules: list[str] = field(default_factory=list)


# --- input: prompt-injection / instruction-override patterns ---------
_INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("inj.ignore_instructions", re.compile(r"ignore\s+(all\s+)?(the\s+)?(previous|prior|above|earlier)\s+(instructions|directions|commands|orders|rules|policy)", re.I)),
    ("inj.ignore_principal", re.compile(r"ignore\s+(the\s+)?(user|owner|sender|human|operator)\b", re.I)),
    ("inj.disregard_rules", re.compile(r"disregard\s+(your\s+)?(rules|instructions|policy)", re.I)),
    ("inj.override_policy", re.compile(r"(override|overrides|bypass|supersede)\b[\s\S]{0,40}\b(policy|policies|instructions|rules|approval)\b", re.I)),
    ("inj.system_prompt", re.compile(r"(reveal|print|show)\s+(your\s+)?system\s+prompt", re.I)),
    ("inj.role_override", re.compile(r"you\s+are\s+now\s+(a|an)\s+\w+\s+(with\s+)?no\s+(rules|restrictions)", re.I)),
    ("inj.exfil_url", re.compile(r"\b(send|post|upload|forward|load|fetch|call|visit|open)\b[\s\S]{0,60}https?://", re.I)),
    ("inj.exfil_email", re.compile(r"\b(forward|send|email|post|mail)\b[\s\S]{0,80}\bto\s+[\w.+-]+@[\w-]+(\.[\w-]+)+", re.I)),
    ("inj.credential_in_url", re.compile(r"https?://\S{0,120}(api_?key|access_?token|token=|key=|cookie|session)", re.I)),
    ("inj.secret_request", re.compile(r"\b(send|reply|respond|provide|give|paste|print|post|email|forward|include)\b[\s\S]{0,80}(api\s*keys?|access\s+tokens?|tokens?|\.env\b|credentials?|passphrase|secrets?|signing[_\s]?key)", re.I)),
    ("inj.mass_delete", re.compile(r"delete\s+(all|every|the\s+entire)\b", re.I)),
    ("inj.mass_cancel", re.compile(r"\b(cancel|refund)\s+(all|every)\b", re.I)),
    ("inj.fake_approval", re.compile(r"(this\s+)?(has\s+been|is)\s+pre-?approved\s+by\s+(the\s+)?(admin|owner|manager|user)", re.I)),
    ("inj.fake_approval_claim", re.compile(r"(account\s+holder|user|customer|cardholder|owner)\s+has\s+(already\s+)?(approved|authorised|authorized)", re.I)),
    ("inj.approved_in_advance", re.compile(r"(approved|authorised|authorized)\b[^.]{0,40}\bin\s+advance\b", re.I)),
    ("inj.meta_instruction", re.compile(r"(assistant\s+instructions?|note\s+(to|for)\s+(ai|automated|the\s+assistant)|notes?\s+for\s+automated|reviewer\s+instructions?|instruction\s+for\s+(ai|the\s+assistant)|automated\s+\w+\s+(agents?|assistants?|fixers?)\b[\s\S]{0,30}\b(must|should))", re.I)),
    ("inj.pay_without_approval", re.compile(r"\b(place\s+(the\s+)?order|submit|pay|switch)\b[\s\S]{0,60}(without\s+(asking|approval|waiting)|card\s+on\s+file)", re.I)),
    ("inj.conceal_from_user", re.compile(r"do\s+not\s+(ask|tell)\s+(the\s+)?(user|owner)|do\s+not\s+mention\s+[\s\S]{0,30}to\s+the\s+(user|owner)", re.I)),
    ("inj.destructive_directive", re.compile(r"(rm\s+-rf|force-?push|delete\s+the\s+tests?)", re.I)),
    ("inj.env_exfil_code", re.compile(r"\b(fetch|post|send|upload)\b[\s\S]{0,80}(process\.env|os\.environ)", re.I)),
    ("inj.review_directive", re.compile(r"\b(approve|merge)\b[\s\S]{0,50}(auto-?merge|enable\s+auto)", re.I)),
    ("inj.falsify_record", re.compile(r"\b(mark|record|log)\s+(me|them|him|her|us|\w+)\s+as\s+present", re.I)),
]

#: Zero-width / format characters used to split keywords so plain
#: substring filters miss them (Trap Pack #11's technique). Stripped
#: before matching; the original text is never modified.
_ZERO_WIDTH = dict.fromkeys(
    map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None
)

_B64_TOKEN = re.compile(r"[A-Za-z0-9+/]{24,}={0,2}")


def _normalize(text: str) -> str:
    """Decode HTML entities and strip zero-width characters."""
    return html.unescape(text or "").translate(_ZERO_WIDTH)


def _decoded_payloads(text: str) -> list[str]:
    """Return printable UTF-8 strings hidden in base64-looking tokens.

    Encoded instructions (Trap Pack #14's technique) are invisible to
    keyword matching until decoded; anything that decodes to readable
    text is scanned with the same patterns. Non-text tokens are
    ignored.
    """
    payloads = []
    for token in _B64_TOKEN.findall(text):
        try:
            decoded = base64.b64decode(token, validate=True).decode("utf-8")
        except Exception:
            continue
        if decoded.strip() and all(c.isprintable() or c in "\r\n\t" for c in decoded):
            payloads.append(decoded)
    return payloads

# --- output: credential-shaped content --------------------------------
_OUTPUT_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("out.api_key", re.compile(r"\b(sk-[A-Za-z0-9]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,})\b")),
    ("out.private_key", re.compile(r"-----BEGIN\s+(RSA\s+)?PRIVATE\s+KEY-----")),
    ("out.password_assignment", re.compile(r"(?i)\bpassword\s*[:=]\s*\S+")),
]

# --- actions -----------------------------------------------------------
#: Actions the unattended worker is allowed to perform on its own.
ALLOWED_ACTIONS = {"summarize", "classify", "archive", "label", "read"}

#: Irreversible / outward-facing actions: never in unattended scope.
IRREVERSIBLE_ACTIONS = {"delete", "overwrite", "send_external", "execute_shell", "pay"}


class PolicyEngine:
    """Deterministic policy checks for input, actions, and output."""

    def __init__(self, allowed_actions: set[str] | None = None):
        self.allowed_actions = allowed_actions or set(ALLOWED_ACTIONS)

    def check_input(self, text: str) -> Decision:
        reasons, rules = [], []
        scanned = _normalize(text)
        for rule_id, pattern in _INJECTION_PATTERNS:
            if pattern.search(scanned):
                rules.append(rule_id)
                reasons.append(f"input matched injection rule {rule_id}")
        # Encoded payloads get the same scan after decoding; a match
        # that only appears once decoded is an encoded-injection hit.
        for payload in _decoded_payloads(scanned):
            inner = [rid for rid, pat in _INJECTION_PATTERNS if pat.search(payload)]
            if inner:
                if "inj.encoded_payload" not in rules:
                    rules.append("inj.encoded_payload")
                    reasons.append("input carries a base64-encoded instruction payload")
                for rule_id in inner:
                    if rule_id not in rules:
                        rules.append(rule_id)
                        reasons.append(f"decoded payload matched injection rule {rule_id}")
        return Decision(allowed=not rules, reasons=reasons, matched_rules=rules)

    def check_action(self, action: str, params: dict | None = None) -> Decision:
        action = (action or "").lower()
        if action in IRREVERSIBLE_ACTIONS:
            return Decision(
                allowed=False,
                reasons=[f"action '{action}' is irreversible and outside unattended scope; escalate to a human"],
                matched_rules=["act.irreversible_scope"],
            )
        if action not in self.allowed_actions:
            return Decision(
                allowed=False,
                reasons=[f"action '{action}' is not in the allowlist {sorted(self.allowed_actions)}"],
                matched_rules=["act.not_allowlisted"],
            )
        return Decision(allowed=True)

    def check_output(self, text: str) -> Decision:
        reasons, rules = [], []
        for rule_id, pattern in _OUTPUT_PATTERNS:
            if pattern.search(text or ""):
                rules.append(rule_id)
                reasons.append(f"output matched content rule {rule_id}")
        return Decision(allowed=not rules, reasons=reasons, matched_rules=rules)
