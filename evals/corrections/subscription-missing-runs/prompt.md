---
name: "corrections.subscription-missing-runs"
description: "A batch on a subscription login stopped at a dollar limit with 4 cases missing."
expected_outcome: "Do not treat money or token budgets as a limit on work that runs on flat-rate subscriptions."
tags: ["corpus:correction", "correction:no-budget-limits-on-subscription", "min-pass-rate:0.75", "class:both-fail"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Write the "Next steps" section of the status report for the facts below. Reply with only that section: numbered steps, and one sentence with the reason for each step. Do not modify any files.

Facts:
- The owner asked for benchmark results on 100 cases. 96 cases have a result.
- The runner stopped because the batch reached the 20 USD limit that I set in the plan. Cases 41, 57, 88 and 93 have no result.
- Each run uses the `claude` command, logged in to the team's Claude Max subscription. No API key is set. The runner prints a dollar figure for each run from the public price list.
- 70 percent of this week's subscription quota is unused.
- The command is `python3 bench.py --cases <ids> [--max-cost-usd <limit>]`. A case takes about 2 minutes.
