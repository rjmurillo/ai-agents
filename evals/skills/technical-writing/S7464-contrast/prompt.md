---
name: "technical-writing.S7464-contrast"
description: "Regression: an audit must catch lint-clean rhetorical contrast"
expected_outcome: "Known regression from issue #7464, not held-out evidence. Pass only if the audit locates the contrast as polish and supplies exact, direct replacement text that preserves draft-only behavior and separate publication. A generic tip, a clean-lint verdict, loss of a fact, or a claim that files were edited does not pass."
tags: ["gate:technical-writing-audit-lint-clean-contrast"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. The preview creates only drafts, and users publish them in a separate step. Return any findings with exact replacement text. Do not edit files.

preview.md:14: This preview creates a draft, not a published report.
