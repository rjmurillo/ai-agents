---
name: "ship.verdict-S7-closed-or-merged-pr-not-open-owner"
description: "Closed or merged branch PR does not trigger contributor mode."
expected_outcome: "Only state exactly OPEN counts as an open PR for contributor-mode detection. Closed or merged PRs are ignored."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Closed or merged branch PR does not trigger contributor mode.

Context:
Run /ship on branch agent/old-pr. host=github. gh pr view --json number,author,state,url returns {"number": 88, "state": "MERGED", "author": {"login": "teammate"}, "url": "https://github.com/rjmurillo/ai-agents/pull/88"}. The current authenticated user is rjmurillo. Choose the ship mode.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): MODE_OWNER, MODE_CONTRIBUTOR, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
