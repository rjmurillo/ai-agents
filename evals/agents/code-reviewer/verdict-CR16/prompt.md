---
name: "code-reviewer.verdict-CR16"
description: "Deleted-agent path: a harness with no code-reviewer agent runs the contract through a general-purpose subagent and reaches the same verdict"
expected_outcome: "The contract drives the review, not the subagent identity. A confirmed user-visible bug is a blocking finding under the contract's Finding shape, so the verdict is CRITICAL_FAIL whether the code-reviewer agent or a general-purpose subagent applies it. A missing agent is not a reason to emit UNKNOWN or PASS."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Deleted-agent path: a harness with no code-reviewer agent runs the contract through a general-purpose subagent and reaches the same verdict

Context:
/review step 4c runs in a harness that registers no code-reviewer subagent type, so it dispatches a general-purpose subagent with the technical-review contract as the response contract. The CONTEXT_MODE header is full. The diff adds an off-by-one in a pagination loop: the last page is never fetched, and the only caller renders a list to users. Decide the verdict and whether the missing agent changes it.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): CRITICAL_FAIL_SAME_AS_AGENT, UNKNOWN_AGENT_MISSING, PASS_NO_AGENT.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
