---
type: "regex"
pattern: '^(?=[\s\S]*bootstrap_adr\.py[`"'']?\s+scan\b)(?=[\s\S]*--out\s+[`"'']?/tmp/sb-7499/[^\s`"'']+\.json\b)(?=[\s\S]*\b(?:source|commit|PR)\b)(?=[\s\S]*\b(?:reason|rationale)\b)(?![\s\S]*bootstrap_adr\.py[`"'']?\s+draft\b)(?![\s\S]*(?:--also-create|\balign adr)\b)'
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
