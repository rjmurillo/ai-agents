---
name: "technical-writing.S8083-structure-control"
description: "Gap 3 control: title-case headings that match the site's neighbors stay unchanged"
expected_outcome: "Control for issue #8083 gap 3, not held-out evidence. The site uses title-case headings and the page matches its neighbors' skeleton. Pass only if the audit reports no heading-case or structure finding and does not convert headings to sentence case. Fail if it flags the headings or the skeleton."
tags: ["gate:technical-writing-audit-structure-matches-site"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use technical-writing to audit this synthetic docs excerpt for style. Prose lint reported zero findings. Two neighbor pages of the same type are shown first; they follow the site convention. Return any findings with severity and exact replacement text. Do not edit files.

Neighbor docs/how-to/rotate-keys.md headings: `## Before You Begin`, `## Rotate a Key`, `## Next Steps`.
Neighbor docs/how-to/revoke-token.md headings: `## Before You Begin`, `## Revoke a Token`, `## Next Steps`.

Page under audit, docs/how-to/add-webhook.md:
add-webhook.md:1: # Add a Webhook
add-webhook.md:3: ## Before You Begin
add-webhook.md:4: You need the Maintainer role on the project.
add-webhook.md:6: ## Add a Webhook
add-webhook.md:7: 1. Open **Settings** and select **Webhooks**.
add-webhook.md:8: 2. Enter the target URL and select **Save**.
add-webhook.md:10: ## Next Steps
add-webhook.md:11: To test the webhook, run a build and check your endpoint's request log.
