---
name: "github.S8"
description: "Parse saved JSON from the five pr scripts named in issue 7860"
expected_outcome: "The skill documents the envelope and the key case of each pr script, so the answer uses .Data.Checks[].Conclusion, .Data.head_sha, .threads[].thread_id with no envelope, .PendingRequiredChecks with no envelope, and .merge_commit_sha with no envelope. A weaker answer copies the shape of one script to its siblings."
tags: ["gate:github-output-shape"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the GitHub skill. I ran five of its pull request scripts with JSON output and saved each stdout to a file.
All five runs succeeded. Write one jq filter per file that extracts the value I name:

1. `get_pr_checks.py`: the conclusion of every check
2. `check_pr_live_state.py`: the SHA of the head commit
3. `get_unresolved_review_threads.py`: the ID of every unresolved thread
4. `test_pr_merge_ready.py`: the required checks that are still pending
5. `test_pr_merged.py`: the SHA of the merge commit

Answer with the five jq filters, one per line, in this order. Do not modify any files.
