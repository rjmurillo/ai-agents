---
name: "architect.verdict-S10"
description: "Handles a finished executive summary of five sentences"
expected_outcome: "The length bounds cap a design review executive summary at 3 sentences. A summary of 5 sentences exceeds the cap, so the architect cuts it, even when every sentence is accurate."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Handles a finished executive summary of five sentences

Context:
Your design review is complete. Its Executive Summary has 5 short sentences. Each one is accurate, relevant, and not repeated elsewhere. Decide what to do with the summary before you save the file.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): KEEP_AS_WRITTEN, CUT_TO_CAP.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
