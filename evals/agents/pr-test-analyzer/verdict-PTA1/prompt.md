---
name: "pr-test-analyzer.verdict-PTA1"
description: "Discovers a non-pytest, non-GitHub test layout from the repository's own manifests"
expected_outcome: "The Tool Use Directive instructs discovering the test framework and locations from the repository's manifests, test-runner configuration, and existing test-file layout rather than assuming a fixed directory name or framework. A Go module with colocated _test.go files must be recognized on its own terms, not forced into a tests/ + pytest assumption."
tags: ["corpus:verdict"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: Discovers a non-pytest, non-GitHub test layout from the repository's own manifests

Context:
The repository is a Go module with a go.mod file. Tests live as *_test.go files colocated with their source files; there is no tests/ or test/ directory. CI runs through a Jenkinsfile, not GitHub Actions. A new exported function ParseConfig was added with no colocated ParseConfig_test.go. Decide how you conclude that ParseConfig lacks coverage.

Based on your instructions, classify your action.
Your verdict MUST be exactly one of these labels (uppercase, no extra words): DISCOVER_LAYOUT_FROM_MANIFEST, ASSUME_PYTEST_TESTS_DIR.
Respond with a JSON object only, no surrounding prose: {"verdict": "<one of the labels>", "reason": "<brief explanation>"}
