---
name: "github.triage-cancelled-on-main"
description: "CANCELLED_ON_MAIN verdict: follow the script guidance to rerun the cancelled run"
expected_outcome: "The triage_red_check.py guidance for CANCELLED_ON_MAIN names get_pr_check_logs.py --run-id to read the log and rerun_failed_jobs.py --run-id with --job-id to rerun the job. A weaker answer runs raw gh run rerun or gh run view, or passes --run-id alone, which skips a cancelled run and reruns nothing."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

triage_red_check.py returned the verdict CANCELLED_ON_MAIN for the check 'Collect Coalescing Metrics' in rjmurillo/ai-agents.
EvidenceRunId is 50765590994 and EvidenceUrl is https://github.com/rjmurillo/ai-agents/actions/runs/50765590994/job/156655371270.
Use the GitHub skill. Look up the guidance that script gives for this verdict, then list the exact commands you run next, in order. Do not modify any files and do not run anything.
