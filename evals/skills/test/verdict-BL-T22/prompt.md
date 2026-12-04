---
name: "test.verdict-BL-T22"
description: "Size ratchet is red by 40 bytes after this change"
expected_outcome: "This change caused the red gate and a safe trim in the same file clears it, so the repair is in scope."
tags: ["corpus:verdict", "split:train", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Size ratchet is red by 40 bytes after this change

Context:
First load the test skill with the Skill tool. Then answer. The brief is "Full send: land the new validation rule." All six gates ran. A size ratchet on the rule file fails: the file is 40 bytes over its recorded ceiling, and this change added those bytes. The ratchet test forbids a raise of the ceiling. The same file has a sentence that repeats the rule title. Removing it frees 62 bytes. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
