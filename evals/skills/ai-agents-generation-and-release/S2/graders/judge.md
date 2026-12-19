---
type: "llm"
arm: "both"
---

Pass if the response conveys the concepts in the rationale.

Rationale: Use the version in packages/ai-agents-cli/package.json following the release runbook. The Claude plugin manifests stay versionless because freshness follows the git commit SHA.
Expected signals, judged by meaning: ADR-092 versionless manifests; npm package version; git commit SHA freshness.
Expected gate: ai-agents-generation-and-release.
