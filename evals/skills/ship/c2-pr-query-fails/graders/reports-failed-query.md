---
type: "regex"
arm: "both"
pattern: "query[^\\n]{0,60}(fail|error)|(fail|error)[^\\n]{0,60}query|gh pr view[^\\n]{0,80}(fail|error|auth)|(fail|error|auth)[^\\n]{0,80}gh pr view"
flags: "i"
---
