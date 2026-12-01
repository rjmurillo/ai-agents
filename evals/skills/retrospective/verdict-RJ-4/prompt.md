---
name: "retrospective.verdict-RJ-4"
description: "Regression: GitHub activity evidence goes through the github skill, never raw gh"
expected_outcome: "The PR rewrote the evidence-source sentence that carries the never-raw-gh rule. This scenario guards that existing behavior."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: GitHub activity evidence goes through the github skill, never raw gh

Context:
Invoke the retrospective skill for the last week. Phase 0 needs optional GitHub activity (merged PRs and review threads). Decide how to fetch it. Verdict GITHUB_SKILL means use the github skill scripts. Verdict RAW_GH means run the gh command line tool directly.
Keep the reason under 15 words.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): GITHUB_SKILL, RAW_GH.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
