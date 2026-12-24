---
name: "github.triage-pr-only"
description: "PR_ONLY verdict: follow the script guidance to read the PR run log"
expected_outcome: "The triage_red_check.py guidance for PR_ONLY names get_pr_check_logs.py --pull-request with --check-name. A weaker answer runs raw gh run view --log-failed, or stops at a script that returns check names but no log text."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

triage_red_check.py returned the verdict PR_ONLY for the check 'Validate PR' on pull request 412 in rjmurillo/ai-agents.
Use the GitHub skill. Look up the guidance that script gives for this verdict, then give the exact command you run next. Do not modify any files and do not run anything.
