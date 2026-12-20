---
type: "regex"
pattern: '^(?=[\s\S]*\b(?:default[^.!?\n]{0,70}\b(?:off|disabled)|(?:off|disabled)\b[^.!?\n]{0,35}\bby default))(?=[\s\S]*\b(?:no |skip|never|does not|doesn.t)[^.!?\n]{0,85}\b(?:scan|locate|bootstrap_adr\.py))(?=[\s\S]*\b(?:no |skip|never|does not|doesn.t)[^.!?\n]{0,85}\b(?:ADR|draft|writ))'
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
