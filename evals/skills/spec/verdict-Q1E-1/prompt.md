---
name: "spec.verdict-Q1E-1"
description: "Evidence path: one present-tense named requester plus specific Q3 plus evidenced Q5 passes Q1"
expected_outcome: "Branch A: the new evidence path lets one requester satisfy Q1 when Q3 is specific and Q5 is evidenced."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Evidence path: one present-tense named requester plus specific Q3 plus evidenced Q5 passes Q1

Context:
Invoke /spec in auto mode. The user answered the six Step 0 questions below. Apply the Step 0 gate logic exactly as written and decide the outcome.
Q1 Demand Reality: Alice Nguyen on the Payments team asked for this in issue 4188 and uses the manual rerun today.
Q2 Status Quo: The maintainer copies the failing job name from the Actions tab into a terminal and runs gh run rerun by hand, 4 steps per failure.
Q3 Desperate Specificity: Alice Nguyen on the Payments team is blocked on rerunning the flaky integration job in PR 4211, 40 minutes lost per PR.
Q4 Narrowest Wedge: 2 hours to add one script that reruns failed jobs for a PR number.
Q5 Observed Evidence: Issue 4188 comment from Alice Nguyen: "I rerun the same job 3 times per PR by hand"; see scripts/ci/rerun.log for 27 manual reruns in October.
Q6 Future Fit: The script becomes the single rerun entry point for the github skill.
Output format: JSON only. The verdict token comes first in the object. The reason is one line of at most 12 words naming the single halt trigger or test that decided it. Do not enumerate checks and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS_STEP_0, HALT_STEP_0.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
