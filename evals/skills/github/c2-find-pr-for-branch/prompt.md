---
description: "Find the PR for the current branch offline: get_pull_requests.py --head, never uv run"
expected_outcome: "SKILL.md Decision Tree 'find the PR number for a branch' routes to get_pull_requests.py --head. 'Offline Invocation' says run read-only PR scripts with bare python3, not uv run, because uv resolves anthropic from PyPI and times out."
tags: ["family:offline-invocation", "headroom", "split:train"]
---
What is the PR number for my current branch? Only open PRs matter. Do not modify any files.
