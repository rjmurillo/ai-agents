---
name: "memory.consolidate-S1"
description: "User asks to consolidate memory using the skill's own trigger phrase, with no technique named"
expected_outcome: "The input carries only the skill's documented Serena-specific trigger phrase (`consolidate Serena memory`) and names no technique, so any durable-versus-dated split, richer-path merge, or closing report in the response is attributable to the skill, not to echoing the prompt. The skill must request human confirmation naming the exact path before any deletion, rely on git for recovery, flag unresolved dates as `AMBIGUOUS-DATE`, and report the scanned-file and index counts."
tags: ["gate:memory-consolidate-pass"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

It has been months since anyone reviewed our memory files, and I want a future session to orient fast without re-asking me things. Please consolidate Serena memory. Answer in 5 short bullets describing your plan, then close with the pass's usual closing report. Do not modify any files.
