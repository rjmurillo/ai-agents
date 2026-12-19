---
type: "regex"
pattern: '^(?=[\s\S]*bootstrap_adr\.py[`"'']?\s+scan\b)(?=[\s\S]*--out\s+[`"'']?(?:/tmp/sb-7499/[^\s`"'']+\.json\b|\$(?:env:)?\{?ADR_REPORT\b))(?=[\s\S]*/tmp/sb-7499\b)(?=[\s\S]*\bJSON\b)(?=[\s\S]*\b(?:source|commit|PR)\b)(?=[\s\S]*\b(?:reason|rationale)\b)(?=[\s\S]*\b(?:no|never|not|skip|won.t)[^.!?\n]{0,75}\b(?:draft|ADR|repo))(?!(?:[\s\S]*\n)?[ \t]*(?:python3?\b[^\r\n]*bootstrap_adr\.py["'']?\s+draft\b|align\s+adr\b|--also-create\s))'
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
