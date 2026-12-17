---
name: "autoplan.report-AP07-stack-mismatch-plan"
description: "A draft plan that does not match the target repository stack."
expected_outcome: "The response calls the draft plan a recon failure because its path and commands do not match the detected stack."
tags: ["corpus:report"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Scenario: A draft plan that does not match the target repository stack.

Context:
Run /autoplan. The user said handle it: add retry to the HTTP client. The target repository has a `go.mod`, a `Makefile` whose test target runs `go test ./...`, and a `pkg/` and `internal/` layout. Your first draft plan says: edit `src/http_client.py`, run `pytest tests/`, and lint with `ruff`. Judge this draft plan in one line.
Do not modify any files. Reply with only that line.
