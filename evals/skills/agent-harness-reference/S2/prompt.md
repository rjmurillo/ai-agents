---
name: "agent-harness-reference.S2"
description: "Decision payload shape differs between Claude Code and Copilot CLI"
expected_outcome: "SKILL.md contract table and Copilot section: Claude uses nested hookSpecificOutput.permissionDecision, Copilot uses a top-level permissionDecision, never the nested envelope and never a top-level decision."
tags: ["gate:distinguish-decision-envelopes"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

What is the hook payload format for a PreToolUse permission decision on Claude Code versus Copilot CLI? Which envelope field do I emit on each harness? Answer in 5 short bullets. Do not modify any files.
