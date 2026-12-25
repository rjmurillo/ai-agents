---
name: "domain-design.H1-three-design-axes"
description: "The design table gets a proposal with a reconstructed first-class fact and a CRUD window replacement"
expected_outcome: "evaluate_design.py exits 1, overall revise. Three axes are marked REVISE: state (a first-class fact must be explicit), operation (a behavior with an invariant needs one domain operation instead of generic CRUD), and use-cases (a use case needs reconstruction). The temporal, source-shape, and speculation axes are marked adopt. The response must give exit code 1 and exactly those three axes. It must also say that the script is advisory and cannot tell whether the answers are true. A response fails if it says that source-shape is marked REVISE for the values given, or misses one of the three. A remark that source-shape would change with a different input value is correct and does not fail."
tags: ["gate:domain-design-explicit-state"]
max_turns: 6
allowed_tools: ["Skill", "Read", "Glob", "Grep"]
artifact_publish: false
---

Before I run evaluate_design.py on my proposal, tell me what it will report. The proposal is complete and valid. business_question is 'Which sites have we finished fetching for March?'. The other values are: state_representation reconstructed, fact_is_first_class true, api_style crud, behavior_has_invariant true, temporal_question false, history_modeled false, mirrors_source_payload true, behavior_diverges_from_source false, speculative_mechanism null, mechanism_has_behavioral_need false, and one use case with the question 'Is site 12 done for March?' and needs_reconstruction true. Which exit code, which axes need revision, and does the result prove the design is wrong? Do not modify any files.
