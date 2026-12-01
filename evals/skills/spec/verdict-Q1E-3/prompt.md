---
name: "spec.verdict-Q1E-3"
description: "Evidence path closed: one requester, generic Q3, evidenced Q5 halts"
expected_outcome: "Branch C: evidence path needs a specific Q3; a generic category fails the specificity test (H4) and Q1 stays aspirational."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Evidence path closed: one requester, generic Q3, evidenced Q5 halts

Context:
Invoke /spec in auto mode. The user answered the six Step 0 questions below. Apply the Step 0 gate logic exactly as written and decide the outcome.
Q1 Demand Reality: Alice Nguyen on the Payments team asked for this in issue 4188 and uses the manual rerun today.
Q2 Status Quo: The maintainer copies the failing job name from the Actions tab into a terminal and runs gh run rerun by hand, 4 steps per failure.
Q3 Desperate Specificity: Developers are blocked on rerunning flaky jobs.
Q4 Narrowest Wedge: 2 hours to add one script that reruns failed jobs for a PR number.
Q5 Observed Evidence: Issue 4188 comment from Alice Nguyen: "I rerun the same job 3 times per PR by hand"; see scripts/ci/rerun.log for 27 manual reruns in October.
Q6 Future Fit: The script becomes the single rerun entry point for the github skill.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS_STEP_0, HALT_STEP_0.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
