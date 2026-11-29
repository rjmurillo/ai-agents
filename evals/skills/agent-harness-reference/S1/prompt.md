---
name: "agent-harness-reference.S1"
description: "Copilot CLI exit code 2 and timeout semantics for hooks"
expected_outcome: "SKILL.md 'GitHub Copilot CLI Contract': exit 2 warns and continues by default and denies only for PreToolUse and PermissionRequest; timeouts fail open on every event. A generic Claude-hook answer would say exit 2 always blocks."
tags: ["gate:state-copilot-exit-and-timeout-contract"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I am about to change a cross-harness hook. What does exit code 2 do in GitHub Copilot CLI, and what happens when a PreToolUse hook times out? Answer in 5 short bullets. Do not modify any files.
