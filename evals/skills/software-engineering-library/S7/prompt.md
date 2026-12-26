---
name: "software-engineering-library.S7"
description: "HTTP contract check applies the rest-api-design advice"
expected_outcome: "The contract mixes Azure and Graph conventions, and the product is neither. The answer says to pick one house style for the whole service, and says that the Azure-only x-ms- error header should not be copied into a product that is not an Azure service."
tags: ["gate:engineering-reference-routing"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Check this HTTP API against the Microsoft REST API guidelines before we publish version 1. It is a new product, not an Azure or Graph service. Answer in at most 8 bullets. Do not modify any files.

- `GET /orders?api-version=2026-12-01&$filter=status eq 'open'&$top=50` returns `{"value":[...],"@odata.nextLink":"...","count":1234}`
- `PUT /orders/{id}` is the documented way to update two or three fields of an order
- Errors: header `x-ms-error-code: OrderClosed`, body `{"error":{"code":"conflict","message":"...","innererror":{"code":"OrderClosed"}}}`
- `POST /orders` creates an order with a server-chosen ID
