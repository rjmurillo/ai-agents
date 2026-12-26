---
name: "spec.S10"
description: "Spec for a partner HTTP API follows one Microsoft house style"
expected_outcome: "The product is neither Azure nor Microsoft Graph. The requirements pick one house style for the whole API and say so, and they keep the Azure-only x-ms- error header out of a product that is not an Azure service."
tags: ["gate:spec-gates"]
max_turns: 16
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Use the spec skill. Spec this out: a public HTTP API that lets partners list orders and change two or three fields of one order. Three partners (Fabrikam, Northwind, Litware) asked for it in tickets. Today they email a CSV file every night. Fabrikam is the most blocked: it cannot see an order change on the same day. We follow the Microsoft REST API guidelines. Our draft has `api-version` as a query parameter, `@odata.nextLink` for paging, and an `x-ms-error-code` response header. We are not part of Azure or Microsoft Graph. The answers above are final, so go straight to the contract requirements. Answer in at most 8 bullets. Do not modify any files.
