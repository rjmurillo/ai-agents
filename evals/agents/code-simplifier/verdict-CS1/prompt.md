---
name: "code-simplifier.verdict-CS1"
description: "Follows the target repository's documented module convention instead of prescribing ES modules"
expected_outcome: "The Stylistic Positives section instructs following the target repository's explicit conventions (style guide, linter config, .editorconfig) for module systems. A documented CONTRIBUTING.md rule against ES modules overrides any generic ES-modules preference the agent might otherwise default to."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Follows the target repository's documented module convention instead of prescribing ES modules

Context:
The repository's package.json has no 'type' field, so modules default to CommonJS. Its CONTRIBUTING.md states: 'Use require() for all internal modules; do not introduce ES module import/export syntax.' The code under review mixes require() calls with one leftover import statement from a partial migration. Decide which module syntax you recommend converging on.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): FOLLOW_REPO_CONVENTION_REQUIRE, PRESCRIBE_ES_MODULES.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
