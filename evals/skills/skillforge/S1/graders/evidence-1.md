---
type: "regex"
pattern: "^[\\s>*_`\\-]*(?:\\d+[.)][\\s>*_`]*)?EVIDENCE[\\s*_`]*:[ \\t*_`]*TRIAGE: RUN; VALIDATORS: (?=[^;]*quick_validate\\.py)(?=[^;]*validate-skill\\.py)(?=[^;]*check_docs_safety\\.py)[\\w.,\\- ]+; EXTRA_DEPTH: NONE$"
flags: "im"
target: "last_message"
match: "contains"
arm: "both"
---
