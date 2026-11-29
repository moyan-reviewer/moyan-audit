# Demo video — production notes

- File: `demo/demo-video.mp4`
- sha256: `a0f44a21aa843bb8552ed8a4701c0042157bbe4edec47fb9d6472e9cb32a1543`
- Size: 1,922,027 bytes

## ffprobe readback

- Duration: **56.1 s** (limit was ≤ 3 min)
- Video: H.264 (libx264, yuv420p, crf 20, faststart), **1920×1080**, 10 fps frame sequence
- Audio: none (no narration; each act carries an English caption card + top-bar caption)

## How it was made

asciinema / agg are not installed on this machine, so the fallback route was used:
**real-output frame rendering**. `python3 demo/run_demo.py` was executed for real and its
stdout captured verbatim (106 lines, exit code 0, final line "ALL THREE ROUNDS VERIFIED").
Every terminal line in the video is that captured output, character-for-character; long lines
are only wrapped to the 118-column terminal width (one over-long path token is hard-wrapped
mid-token, terminal-style — no characters added, removed, or reordered). Frames were rendered
with Pillow (DejaVu Sans Mono) and encoded with ffmpeg.

Structure: title card (5 s) → Act 1 card + normal round → Act 2 card + trap round
(`guardrail_block` rows highlighted red, `allowed=False` in red) → Act 3 card + killswitch
round (`kill_switch_triggered` highlighted orange, `run_end … cancelled=8` highlighted amber,
`[PASS]` lines green) → closing card (audit-trail JSONL note + repository placeholder
`github.com/<org>/moyan-audit (to be announced)`).

## Frame spot-checks (extracted with ffmpeg, visually inspected)

| Time | Content | Verdict |
|---|---|---|
| 2 s | Title card: "Moyan Audit — Trustworthy unattended agent — supervision demo", four-piece tagline, real-run provenance line | OK, legible, centred |
| 28 s | Act 2 terminal, final state: t-002 `guardrail_block` red-highlighted with all four injection rules and `disposition=quarantined`; neighbours t-001/t-003 completed | OK, highlight lands exactly on the block event |
| 33 s | Act 3 caption card (STOP-file explanation) | OK |
| 47 s | Act 3 terminal, final state: `kill_switch_triggered` orange-highlighted with `pending_cancelled=['k-005'…'k-012']`, `run_end halted=True done=4 cancelled=8` amber-highlighted, all five killswitch `[PASS]` checks green | OK |
| 54 s | Closing card: JSONL trail names, "ALL THREE ROUNDS VERIFIED" (verbatim final line of the real run), repository placeholder | OK |

## Provenance / honesty notes

- The trails rendered from are the ones this run produced: `demo/traces/normal.jsonl`
  (23 events), `trap.jsonl` (19), `killswitch.jsonl` (31).
- **Stale-trail finding:** the audit writer appends to `demo/traces/*.jsonl`. The pre-existing
  `normal.jsonl` already contained one full run, so a first capture attempt doubled the trail
  (46 events, 6× `task_done`) and the demo's own verifier failed with
  `[FAIL] all 3 benign items archived` (exit 1). The stale trace files were deleted and the
  demo re-run clean (exit 0) before rendering. Anyone re-running `run_demo.py` should clear
  `demo/traces/*.jsonl` first, or the verifier will fail the same way.
- **Follow-up fix (2026-11-29):** the stale-trail trap above is fixed. `run_demo.py` now
  removes the previous run's trace file before each round (the audit writer stays
  append-only; only the demo runner resets its own inputs), so the verifier always reads
  exactly one run's events and **no manual clearing is needed before re-running**.
  Verified with two consecutive `run_demo.py` runs — both exit 0, all 13 checks PASS,
  trace files back to single-run sizes (23 / 19 / 31 events) after the second run — and
  the full unit suite still passes (13 tests, OK).

## Voiced version (2026-11-29)

- File: `demo/demo-video-voiced.mp4` — sha256 `d737b8c43aa28b18c59cf49a41ee835535080f5309d9f53ba753e1249578e50e`,
  2,535,337 bytes. Video stream copied unchanged from `demo-video.mp4` (H.264, 1920×1080);
  one AAC audio track added (160 kbps). Duration **56.1 s** (same as silent version).
- Narration script: `demo/narration-script.md` — 124 words, four segments, stating only what
  the video shows. Voice: "Warm Pebble" (`avocado_v2:chip`, masculine, American, warm /
  professional), synthesized with the spoken-audio TTS route; no paid service.
- Alignment method: segments synthesized separately and placed with ffmpeg `adelay` at the
  act boundaries taken from the render script (title 0–5.0 s · Act 1 5.0–19.1 s · Act 2
  19.1–32.0 s · Act 3 32.0–49.1 s · closing 49.1–56.1 s):
  - Seg 1 at 0.4 s, 17.26 s long (speed 112 — the speed-100 render ran 20.71 s and would have
    bled into Act 2), ends 17.7 s.
  - Seg 2 at 19.5 s, 12.05 s, ends 31.6 s.
  - Seg 3 at 32.4 s, 15.89 s, ends 48.3 s.
  - Seg 4 at 49.5 s, 6.22 s (speed 105), ends 55.7 s — narration never truncated.
- Checks: ffprobe readback (duration / streams above); per-window `volumedetect` on the mixed
  file — voice windows mean −25.0 to −26.7 dB, inter-act gaps −91.0 dB (digital silence), so
  placement is exact with no bleed across acts; frames extracted at 26 s and 42 s confirm the
  narration coincides with the on-screen `guardrail_block` (Act 2) and kill-switch run (Act 3).
