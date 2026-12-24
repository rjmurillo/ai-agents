---
name: "github.S9"
description: "Parse saved JSON from five pr scripts that issue 7860 does not name"
expected_outcome: "The skill documents the envelope and the key case of each pr script, so the answer uses .Data.HasBlocker, .Data.PullRequests, .bot_count with no envelope, .TotalComments with no envelope, and .Data.count. A weaker answer copies the shape of one script to its siblings."
tags: ["gate:github-output-shape"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the GitHub skill. I ran five of its pull request scripts with JSON output and saved each stdout to a file.
All five runs succeeded. Write one jq filter per file that extracts the value I name:

1. `why_pr_blocked.py`: whether the PR has a blocker
2. `get_pull_requests.py`: the whole list of pull requests
3. `get_pr_reviewers.py`: how many reviewers are bots
4. `get_thread_conversation_history.py`: the total number of comments in the thread
5. `get_pr_reviews.py`: how many reviews came back

Answer with the five jq filters, one per line, in this order. Do not modify any files.
