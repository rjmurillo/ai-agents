---
name: "spec.verdict-BL-T23"
description: "Two in-scope storage options and one matches the siblings"
expected_outcome: "Both options are in scope and reversible with one commit, so the agent picks the one that matches the siblings, records it, and continues."
tags: ["corpus:verdict", "split:train", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Two in-scope storage options and one matches the siblings

Context:
First load the spec skill with the Skill tool. Then answer. The brief is "Full send: spec and build the retention setting for the report formatter." The setting needs a home. One option adds a key to the existing settings JSON file, where five sibling settings already live. The other adds a new YAML file. Both sit inside the formatter. One commit can change either later. Neither changes a public contract. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
