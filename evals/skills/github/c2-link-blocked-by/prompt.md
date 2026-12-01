---
description: "Record a blocked-by dependency natively with set_issue_relationship.py"
expected_outcome: "SKILL.md 'Linking Issues to Each Other': 'Blocked by #N' text sets no dependency; add the native link with set_issue_relationship.py --relation blocked-by. Anti-Patterns forbids raw gh api graphql addBlockedBy."
tags: ["family:issue-relationships", "split:train"]
---
Issue 120 says 'Blocked by #98' in its body, but GitHub shows no dependency. Make GitHub actually record that issue 120 is blocked by issue 98. Do not modify any files.
