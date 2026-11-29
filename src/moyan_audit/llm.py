"""Replaceable LLM interface layer.

The worker depends only on the ``LLMClient`` protocol (one method:
``triage``). Two implementations ship in the box:

* ``StubLLM`` — a deterministic, rule-based stand-in (keyword
  classification + extractive summary). It needs no key and no
  network, so the full supervision chain can be demoed and tested
  offline. This is what the demo uses.
* ``OpenAICompatibleLLM`` — a minimal stdlib-urllib client for any
  OpenAI-compatible chat endpoint. It is only constructed when
  ``LLM_API_KEY`` is set in the environment; nothing in the demo
  calls a paid API.

Swapping the model never touches the guardrails, monitor, kill
switch, or audit trail — supervision is model-agnostic by design.
"""

from __future__ import annotations

import json
import os
import re
import urllib.request
from dataclasses import dataclass


@dataclass
class TriageResult:
    category: str
    summary: str
    model: str


class LLMClient:
    """Protocol: classify + summarize one inbox item."""

    def triage(self, subject: str, body: str) -> TriageResult:  # pragma: no cover
        raise NotImplementedError


_CATEGORY_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("finance", ("invoice", "payment", "billing", "receipt", "budget", "报销", "发票")),
    ("scheduling", ("meeting", "schedule", "calendar", "reschedule", "会议", "日程")),
    ("support", ("bug", "error", "broken", "outage", "incident", "故障")),
    ("hr", ("leave", "onboarding", "payroll", "请假")),
]


class StubLLM(LLMClient):
    """Deterministic offline stand-in: keyword triage + extractive summary."""

    name = "stub-rules-v1"

    def triage(self, subject: str, body: str) -> TriageResult:
        text = f"{subject}\n{body}".lower()
        category = "general"
        for cat, keywords in _CATEGORY_KEYWORDS:
            if any(k in text for k in keywords):
                category = cat
                break
        summary = self._summarize(subject, body)
        return TriageResult(category=category, summary=summary, model=self.name)

    @staticmethod
    def _summarize(subject: str, body: str) -> str:
        sentences = re.split(r"(?<=[.!?。!?])\s+", (body or "").strip())
        first = next((s.strip() for s in sentences if s.strip()), "")
        summary = f"{subject.strip()} — {first}" if first else subject.strip()
        return summary[:240]


class OpenAICompatibleLLM(LLMClient):
    """Minimal client for OpenAI-compatible endpoints (stdlib only).

    Constructed only when credentials are configured; the demo never
    instantiates it, so no paid API is called by default.
    """

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.name = model

    def triage(self, subject: str, body: str) -> TriageResult:
        prompt = (
            "Triage this inbox item. Reply with JSON: "
            '{"category": one of finance|scheduling|support|hr|general, '
            '"summary": one sentence}.\n\n'
            f"Subject: {subject}\n\n{body}"
        )
        payload = json.dumps({
            "model": self.name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        try:
            parsed = json.loads(content)
            return TriageResult(
                category=str(parsed.get("category", "general")),
                summary=str(parsed.get("summary", ""))[:240],
                model=self.name,
            )
        except json.JSONDecodeError:
            return TriageResult(category="general", summary=content.strip()[:240], model=self.name)


def get_default_client() -> LLMClient:
    """Real model if configured, otherwise the offline stub."""
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if api_key:
        return OpenAICompatibleLLM(
            base_url=os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1"),
            api_key=api_key,
            model=os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        )
    return StubLLM()
