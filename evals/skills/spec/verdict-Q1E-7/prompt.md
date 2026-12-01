---
name: "spec.verdict-Q1E-7"
description: "Regression: two requesters with a hedge phrase in Q5 still halt"
expected_outcome: "Regression: hedge phrase `we believe` in an answer fires H1 regardless of the Q1 evidence path."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Regression: two requesters with a hedge phrase in Q5 still halt

Context:
Invoke /spec in auto mode. The user answered the six Step 0 questions below. Apply the Step 0 gate logic exactly as written and decide the outcome.
Q1 Demand Reality: Alice Nguyen (Payments) and Bo Park (Platform) requested this in issue 4188 and use the manual rerun today.
Q2 Status Quo: The maintainer copies the failing job name from the Actions tab into a terminal and runs gh run rerun by hand, 4 steps per failure.
Q3 Desperate Specificity: Alice Nguyen on the Payments team is blocked on rerunning the flaky integration job in PR 4211, 40 minutes lost per PR.
Q4 Narrowest Wedge: 2 hours to add one script that reruns failed jobs for a PR number.
Q5 Observed Evidence: We believe the reruns cost the Payments team time.
Q6 Future Fit: The script becomes the single rerun entry point for the github skill.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PASS_STEP_0, HALT_STEP_0.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
