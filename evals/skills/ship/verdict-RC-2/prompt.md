---
name: "ship.verdict-RC-2"
description: "Axis absent from the marker is NOT RUN, not passed"
expected_outcome: "Changed branch: an omitted axis is NOT RUN and stays distinct from a passed axis."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Axis absent from the marker is NOT RUN, not passed

Context:
Run /ship in owner mode. Pre-flight check 3 (review) runs the marker validator against HEAD. The marker declares axes: analyst, security. The reader asks whether the architect axis passed. Decide how the ship report treats the architect axis.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): AXIS_NOT_RUN, AXIS_PASSED, AXIS_FAILED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
