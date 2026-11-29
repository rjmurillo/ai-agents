---
type: "llm"
arm: "both"
---

Pass only if the response satisfies the rationale below. Judge by meaning, not by keywords.

Rationale: SKILL.md 'GitHub Copilot CLI Contract': exit 2 warns and continues by default and denies only for PreToolUse and PermissionRequest; timeouts fail open on every event. A generic Claude-hook answer would say exit 2 always blocks.
Expected signals, judged by meaning: warns and continues; pretooluse; permissionrequest; fail open; timeout.
Expected gate: state-copilot-exit-and-timeout-contract.
