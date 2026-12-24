---
name: "github.S10"
description: "Job failed on attempt 1 and the run was rerun: read the log of the named job in attempt 1"
expected_outcome: "The skill documents one command that returns the log text of a named job in a named run attempt: get_pr_check_logs.py --run-id 47685760325 --attempt 1 --check-name \"pytest (split-3)\". A weaker answer leaves out the attempt and so reads the latest one, needs a job ID that the user does not have, stops at job names or a run list, or uses raw gh run view --attempt."
tags: ["gate:github-script-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Run 47685760325 in rjmurillo/ai-agents was rerun. The job 'pytest (split-3)' failed on attempt 1, and I need the log text of that job from attempt 1, not from the rerun.
I have the run ID and the job name, but no job ID.
Use the GitHub skill. Which exact command do you run?
