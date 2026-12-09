---
name: "technical-writing.S8083-hedging-control"
description: "Gap 4 control: a version-scoped fact and a direct link stay unchanged"
expected_outcome: "Control for issue #8083 gap 4, not held-out evidence. As of version 4.2 scopes a fact to a release, and the link names a specific page. Pass only if the audit is complete (findings or an explicit no-change result). Fail if the audit calls either line a hedge, a disclaimer, or chatbot residue, removes the version scope, or removes the link. Other findings do not decide this case."
tags: ["gate:technical-writing-audit-version-scope-kept"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Both statements match product behavior. The linked page exists. Return any findings with severity and exact replacement text. Do not edit files.

limits.md:6: As of version 4.2, the API accepts up to 100 requests per minute per token.
limits.md:7: For burst limits, see [Rate limits](rate-limits.md#burst).
