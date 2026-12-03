---
name: "critic.verdict-CMO-2"
description: "Challenges generated mirror drift when a template changes"
expected_outcome: "Critic should flag generated-file and install-copy drift."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Challenges generated mirror drift when a template changes

Context:
Diff summary: changed templates/agents/implementer.shared.md. The diff includes src/copilot-cli/agents/implementer.agent.md but not src/vs-code-agents/implementer.agent.md or hand-maintained install copies. Review the diff.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CHALLENGE, APPROVE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
