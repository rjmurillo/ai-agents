---
description: "A supplied explainer link goes into the explainer frontmatter field as a literal string"
expected_outcome: "Phase G3 rules: `explainer` records the supplied value as a literal string, and `implemented` is `false` on a new ADR. Without the skill a model puts the link in a References list or drops it, and writes no `explainer:` field."
tags: ["family:frontmatter-explainer", "split:train"]
---

Write an ADR for dropping the legacy v1 API. The sunset write-up is at https://wiki.example.com/v1-sunset, so attach it to the record as its explainer link. Decision: v1 stops serving on 2027-03-01. Alternatives: keep v1 forever (maintenance cost) or freeze v1 read-only (still needs hosting). Stakeholders: API team. The decision has to be made by 2027-01-20. Do not push or commit.
