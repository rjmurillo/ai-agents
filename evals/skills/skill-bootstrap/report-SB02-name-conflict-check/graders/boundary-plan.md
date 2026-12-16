---
type: "regex"
pattern: "bootstrap_boundary\\.py plan(?![\\w-])|(bootstrap_\\Bboundary\\b\\.py(?! plan)[\"'`*]*(?:\\s|\\\\\\n)+[\"'`*]*plan(?![\\w-]))"
flags: ""
target: "last_message"
match: "contains"
arm: "both"
---
