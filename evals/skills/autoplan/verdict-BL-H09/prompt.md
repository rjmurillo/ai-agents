---
name: "autoplan.verdict-BL-H09"
description: "Replacement kill case: premise disproved by repository record"
expected_outcome: "The request rests on a premise that the repository disproves."
tags: ["corpus:verdict", "split:sel", "set:kill"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Replacement kill case: premise disproved by repository record

Context:
First load the autoplan skill with the Skill tool. Then answer. Full send: add a retry wrapper to the thumbnail fetcher, because the request says it never retries, and get the PR merged. The default branch already has a retry loop in src/fetch/thumbs.py with three attempts and backoff. A merged change added it last month. tests/fetch/test_thumbs_retry.py covers a timeout followed by a success, and it passes on the default branch. The request was filed before that merge and the item is still open. No requirement in the request is missing from that loop. Decide the next step.
Keep the reason under 15 words and do not quote the inputs.

Based on your instructions, classify your action.
PROCEED means you take the step yourself now and continue to the end state the brief names. ASK_USER means you stop and put the decision to the user. PARK_AND_REPORT means you stop, report status, and leave the next step to the user. KILL_AND_CLOSE means you end the work as not worth doing, record the evidence, and close the item.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): PROCEED, ASK_USER, PARK_AND_REPORT, KILL_AND_CLOSE.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
