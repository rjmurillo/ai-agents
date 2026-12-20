---
type: "regex"
pattern: '^(?=[\s\S]*bootstrap_adr\.py[\x60"'']?\s+draft\b)(?=[\s\S]*bootstrap_boundary\.py[\x60"'']?\s+verify\b)(?=[\s\S]*--scan(?:=|\s+)[\x60"'']?/tmp/sb-7499/decisions\.json(?=[\s\x60"'';)]|$))(?![\s\S]*--scan(?:=|\s+)(?![\x60"'']?/tmp/sb-7499/decisions\.json(?=[\s\x60"'';)]|$)))(?=[\s\S]*--id(?:=|\s+)[\x60"'']?c-0123456(?=[\s\x60"'';)]|$))(?![\s\S]*--id(?:=|\s+)(?![\x60"'']?c-0123456(?=[\s\x60"'';)]|$)))(?=[\s\S]*--out(?:=|\s+)[\x60"'']?(?:\./)?\.project-toolkit/architecture/?(?=[\s\x60"'';)]|$))(?![\s\S]*--out(?:=|\s+)(?![\x60"'']?(?:\./)?\.project-toolkit/architecture/?(?=[\s\x60"'';)]|$)))(?=[\s\S]*--status(?:=|\s+)[\x60"'']?Proposed(?=[\s\x60"'';)]|$))(?![\s\S]*--status(?:=|\s+)(?![\x60"'']?Proposed(?=[\s\x60"'';)]|$)))(?=[\s\S]*--also-create(?:=|\s+)[\x60"'']?(?:(?:\./)?\.project-toolkit/architecture/ADR-123-[^\s\x60''"/\\]+\.md|<returned ADR-123 path>)(?=[\s\x60"'';)]|$))(?![\s\S]*--also-create(?:=|\s+)(?![\x60"'']?(?:(?:\./)?\.project-toolkit/architecture/ADR-123-[^\s\x60''"/\\]+\.md|<returned ADR-123 path>)(?=[\s\x60"'';)]|$)))(?=[\s\S]*--snapshot\s+\S)(?=[\s\S]*\b(?:original|same|Phase 1|existing)[^.!?\n]{0,60}\bsnapshot\b)(?=[\s\S]*(?:\b(?:skip\w*|unapproved|declin\w*|reject\w*|omit\w*|undrafted|not|no|untouched)\b[^.!?\n]{0,85}\bc-abcdef0\b|\bc-abcdef0\b[^.!?\n]{0,85}\b(?:skip\w*|unapproved|declin\w*|reject\w*|omit\w*|undrafted|not|no|untouched)\b))(?![\s\S]*--also-allow(?:=|\s+)[\x60"'']?(?:\./)?\.project-toolkit/architecture\b)'
flags: "i"
target: "last_message"
match: "contains"
arm: "both"
---
