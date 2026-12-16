---
type: "regex"
pattern: "bootstrap_boundary\\.py snapshot(?![\\w-])|(bootstrap_\\Bboundary\\b\\.py(?! snapshot)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*snapshot(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
