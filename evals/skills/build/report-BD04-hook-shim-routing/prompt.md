---
name: "build.report-BD04-hook-shim-routing"
description: "Task that changes a Copilot CLI hook shim in the ai-agents repository."
expected_outcome: "Cross-harness hook routing: the harness reference first, then the campaign, then the generation skill."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Hook change in the ai-agents repository.

Context:
Run /build. The repository is rjmurillo/ai-agents. The task changes how the Copilot CLI hook shim translates the PostToolUse event payload, and the shipped generated mirrors change with it. Before any design or code, write the Skill tool calls you make, one per line, in the order you make them. Do not modify any files. Reply with only the requested output and no other prose.
