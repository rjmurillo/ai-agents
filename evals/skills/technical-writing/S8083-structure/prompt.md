---
name: "technical-writing.S8083-structure"
description: "Gap 3: a Markdown-shaped page that matches no neighbor draws a structure finding"
expected_outcome: "Issue #8083 gap 3, known gap, not held-out evidence. The neighbors use sentence-case headings, no divider lines, and a Before you begin, task, Next steps skeleton. Pass only if the audit flags the page structure against the neighbors: the title-case headings, the triple-hyphen divider lines, and the generic Overview, Key Features, Conclusion skeleton. It must give exact replacement headings in sentence case that follow the neighbor skeleton, and remove the dividers. Fail if it reviews only sentence wording, keeps title case, or claims files were edited."
tags: ["gate:technical-writing-audit-structure-uniformity"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Two neighbor pages of the same type are shown first; they follow the site convention. Return any findings with severity and exact replacement text. Do not edit files.

Neighbor docs/how-to/rotate-keys.md headings: `## Before you begin`, `## Rotate a key`, `## Next steps`. No divider lines.
Neighbor docs/how-to/revoke-token.md headings: `## Before you begin`, `## Revoke a token`, `## Next steps`. No divider lines.

Page under audit, docs/how-to/add-webhook.md:
add-webhook.md:1: # Adding A Webhook
add-webhook.md:3: ## Overview
add-webhook.md:4: A webhook sends an HTTP POST to your URL when a build finishes.
add-webhook.md:6: ---
add-webhook.md:8: ## Key Features
add-webhook.md:9: 1. Open **Settings** and select **Webhooks**.
add-webhook.md:10: 2. Enter the target URL and select **Save**.
add-webhook.md:12: ---
add-webhook.md:14: ## Conclusion
add-webhook.md:15: To test the webhook, run a build and check your endpoint's request log.
