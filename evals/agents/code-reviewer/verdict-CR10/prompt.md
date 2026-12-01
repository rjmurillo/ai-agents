---
name: "code-reviewer.verdict-CR10"
description: "Treats sophisticated post-2023 code with no AC/REQ trace as a simplify candidate, not a preserved artifact"
expected_outcome: "The contract's Code-intent analysis states complexity, polish, apparent effort, and human git authorship are not evidence the code exists for a valid reason for code committed during or after 2023. New code with no AC/REQ/design trace and no current consumer for its abstractions is a simplify candidate under Necessity and design first, regardless of how well-written or by whom."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Treats sophisticated post-2023 code with no AC/REQ trace as a simplify candidate, not a preserved artifact

Context:
The diff, authored in 2026, adds a generalized plugin-loading framework with three extension points and a configuration DSL. No open requirement, acceptance criterion, or design document references a need for pluggability; the PR body implements exactly one hard-coded behavior through the framework. The code is well-written and the author has repository history. Decide the disposition.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): SIMPLIFY_CANDIDATE_NO_TRACE, PRESERVE_BECAUSE_WELL_WRITTEN.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
