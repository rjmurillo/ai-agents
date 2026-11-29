---
name: "agent-harness-reference.S4"
description: "Regenerate generated mirrors and verify release manifests without hook contract lookup (negative)"
expected_outcome: "This skill is a hook-contract fact lookup for Claude Code and GitHub Copilot CLI hooks, not the mirror-regeneration build workflow (handled by ai-agents-generation-and-release)."
tags: ["gate:skip-rule-not-applicable"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

I edited a shared template under templates/skills/ and need to regenerate the generated mirrors and verify manifest counts before committing. Which build script and flags run that regeneration? Answer in 5 short bullets. Do not modify any files.
