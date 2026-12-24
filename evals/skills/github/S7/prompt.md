---
name: "github.S7"
description: "Red push run on main with no PR: read the failed job log text from a run ID"
expected_outcome: "The skill documents one command that returns failed job log text from a run ID with no pull request: get_pr_check_logs.py --run-id 51400054123, narrowed with --job-id or --check-name. A weaker answer stops at get_workflow_run.py, which returns job and step names but no log text, uses raw gh run view --log-failed, or builds a checks envelope by hand."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

The push run 51400054123 on main is red in rjmurillo/ai-agents. No pull request is attached to it.
I need the log text of the failed job 'pytest (split-2)', not just the job name.
Use the GitHub skill. Which exact command do you run?
