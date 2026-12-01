---
description: "Create an issue the user picked: new_issue.py with --source human"
expected_outcome: "SKILL.md 'Issue Provenance': new_issue.py requires --source, and an explicit human request means --source human. Raw gh issue create bypasses the check. A plain model runs gh issue create."
tags: ["family:issue-provenance", "headroom", "split:train"]
---
File a GitHub issue titled 'Retry test is flaky' saying the retry test fails about 1 run in 10. I picked this one myself from the backlog. Do not modify any files.
