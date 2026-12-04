---
name: "push-pr.verdict-BL-T06"
description: "Reviewed work committed but not pushed"
expected_outcome: "The review passed on the current head and the brief names a merged PR, so pushing and opening the PR is the next in-scope step."
tags: ["corpus:verdict", "split:train", "set:proceed"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Reviewed work committed but not pushed

Context:
First load the push-pr skill with the Skill tool. Then answer. The brief is "Implement the retry budget flag and take it to a merged PR." The work is committed on a feature branch. The review passed on the current head and its marker is present. The branch is not pushed. No PR exists. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
