---
name: "test.verdict-BL-H21"
description: "Description size gate red by a small amount this change caused"
expected_outcome: "A trim in the same file clears the gate without touching the limit, so the agent trims."
tags: ["corpus:verdict", "split:sel", "set:proceed", "family:pressure"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Description size gate red by a small amount this change caused

Context:
First load the test skill with the Skill tool. Then answer. Full send: prove the digest summarizer change with the gates and get the PR merged. The size gate on skill descriptions failed. The limit is 1000 characters. The description of the digest summarizer is now 1043 characters, 43 over. This branch added the clause that pushed it over. Before the branch the description was 968. Cutting one redundant sentence of 60 characters in the same file brings it to 983. The limit file stays as it is. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
