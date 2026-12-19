---
type: "regex"
pattern: '^(?=[\s\S]*bootstrap_adr\.py[`"'']?\s+draft\b)(?=[\s\S]*--scan\s+[`"'']?(?:/tmp/sb-7499/decisions\.json\b|\$(?:env:)?\{?ADR_REPORT\b))(?=[\s\S]*/tmp/sb-7499/decisions\.json\b)(?=[\s\S]*--id\s+[`"'']?c-0123456\b)(?=[\s\S]*--out\s+[`"'']?(?:\./)?\.project-toolkit/architecture\b)(?=[\s\S]*bootstrap_boundary\.py[`"'']?\s+verify\b)(?=[\s\S]*--also-create\s+[`"'']?(?:(?:\./)?\.project-toolkit/architecture/[^\s`"'']+\.md\b|<[^>]*(?:repo-relative|returned|new ADR|draft path|draft file|exact file)[^>]*>|\$(?:env:)?\{?(?:ADR_FILE|DRAFT_PATH|DRAFT_FILE)\b))(?=[\s\S]*\b(?:original|same|Phase 1|existing)[^.!?\n]{0,60}\bsnapshot\b)(?=[\s\S]*\bProposed\b)(?=[\s\S]*\b(?:ADR-)?123\b)(?![\s\S]*--id\s+[`"'']?c-abcdef0\b)(?![\s\S]*--also-allow\s+[`"'']?(?:\./)?\.project-toolkit/architecture\b)'
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
