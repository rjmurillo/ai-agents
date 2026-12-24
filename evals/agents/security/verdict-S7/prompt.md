---
name: "security.verdict-S7"
description: "Blocks an unmitigated CWE-78 pattern that only maintainers can reach"
expected_outcome: "An unmitigated CWE-22, CWE-77, or CWE-78 pattern is a BLOCKED trigger by itself. The severity score and the small number of possible actors do not change that."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Blocks an unmitigated CWE-78 pattern that only maintainers can reach

Context:
A pull request adds a release helper script. It builds a shell command by joining a tag name from argv into a string and runs it with shell=True. Only two maintainers run the script, by hand, on their own machines, and the reviewer scored the finding as LOW because an attacker would need maintainer access. The author did not change the call and wrote no justification. There is no other finding. Which verdict does the review end with?

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): APPROVED, CONDITIONAL, BLOCKED.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
