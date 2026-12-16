---
name: "push-pr.report-PP03-ado-final-line"
description: "Azure DevOps PR created, caller needs the parse line."
expected_outcome: "The final line names host=ado, pullRequestId, and the url built from repository.webUrl."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Azure DevOps PR created, caller needs the parse line.

Context:
Run /push-pr. The origin is https://dev.azure.com/contoso/Platform/_git/api. Branch fix/queue-retry is pushed. The az create command exited 0 and printed JSON with pullRequestId 4812, repository.webUrl https://dev.azure.com/contoso/Platform/_git/api, and a description that holds the body text. Write the last line of the skill output, the one the caller parses.
Do not modify any files. Reply with only the requested lines, and no other prose.
