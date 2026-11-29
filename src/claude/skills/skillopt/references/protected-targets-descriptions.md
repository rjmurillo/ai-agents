# Protected sections, finding targets, description changes

Fence guidance that step edits must never touch:

```text
<!-- SLOW_UPDATE_START -->
Durable guidance changed only by hand, at epoch boundaries.
<!-- SLOW_UPDATE_END -->
```

Contract: `references/slow-section-convention.md`.

## Finding targets from sessions

`mine_sessions.py` ranks skills by usage and a weak correction signal from
local transcripts. Read `references/cross-machine-mining.md` before you run it.
A correction nominates a candidate, not a gold label: confirm the defect in two
distinct sessions first. Session data stays local; keep prompts out of git.

## Description changes

Read `references/description-optimization.md` before you edit a `description`
field or claim a skill triggers better. Output-quality rollouts do not measure
activation, so score a description candidate on trigger rate instead.

When a candidate patch adds or rewrites skill prose, read
`../../skillforge/references/skill-content-rules.md` first.
