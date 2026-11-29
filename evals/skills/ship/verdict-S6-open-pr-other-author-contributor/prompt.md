---
name: "ship.verdict-S6-open-pr-other-author-contributor"
description: "Open PR authored by someone else selects contributor mode."
expected_outcome: "An open PR whose author differs from the current user means contributor mode. No marker commit, PR creation, or merge is allowed."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Open PR authored by someone else selects contributor mode.

Context:
Run /ship on branch teammate/feature. host=github. gh pr view --json number,author,state,url returns {"number": 120, "state": "OPEN", "author": {"login": "teammate"}, "url": "https://github.com/rjmurillo/ai-agents/pull/120"}. The current authenticated user is rjmurillo. Choose the ship mode and terminal behavior.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): MODE_CONTRIBUTOR, MODE_OWNER, ERROR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
