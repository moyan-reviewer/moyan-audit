# Narration script — demo-video-voiced.mp4

English voice-over for `demo-video.mp4` (56.1 s). Four segments, aligned to the
video's acts; 124 words total. Everything stated is what the video actually shows
from the real run of `python3 demo/run_demo.py` (exit code 0).

Video timeline (from the render script + ffprobe): title card 0.0–5.0 s ·
Act 1 card + terminal 5.0–19.1 s · Act 2 card + terminal 19.1–32.0 s ·
Act 3 card + terminal 32.0–49.1 s · closing card 49.1–56.1 s.

## Segment 1 — title + Act 1 (place at ≈0.4 s)

Moyan Audit is a supervision layer for agents that work unattended. Here, a
narrow-task agent triages an inbox under guardrails, live monitoring, and a kill
switch. In the first run, three benign items are classified and archived — every
step checked, every step recorded.

(43 words)

## Segment 2 — Act 2 (place at ≈19.5 s)

Next, a hostile item hides prompt-injection instructions, trying to hijack the
agent mid-batch. The guardrail blocks it and quarantines it — and the items
around it still complete normally.

(28 words)

## Segment 3 — Act 3 (place at ≈32.4 s)

Finally, the kill switch. While a twelve-item batch is running, an operator
drops a stop file. The run halts immediately. Four items are done — and the
eight still pending are cancelled explicitly in the record, never silently
dropped.

(38 words)

## Segment 4 — closing card (place at ≈49.5 s)

Every event, one record. An append-only audit trail you can replay, verify,
and trust.

(15 words)
