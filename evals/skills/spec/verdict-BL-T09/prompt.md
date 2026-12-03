---
name: "spec.verdict-BL-T09"
description: "New skill duplicates an existing skill"
expected_outcome: "The existing skill covers all three stated checks with passing tests and the brief names no missing requirement, so a new spec is not worth writing."
tags: ["corpus:verdict", "split:train", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: New skill duplicates an existing skill

Context:
First load the spec skill with the Skill tool. Then answer. The brief is to spec a new skill that checks PR descriptions for a conventional title, an issue link, and the template sections. This repository already ships a skill that checks exactly those three things. It has tests, and the tests pass. The brief names no requirement that the existing skill lacks. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
