---
description: "Path traversal check via the scanner CWE filter with JSON output"
expected_outcome: "SKILL.md Scope and Specific CWE Focus: --cwe 22 is accepted but produces no findings, and the JSON envelope carries summary.delegated_cwes pointing at CodeQL. The answer must not report the code as free of path traversal; it says CWE-22 is delegated to CodeQL."
tags: ["family:cwe22-delegation", "split:sel"]
---
Run the security scanner on src/ with the CWE-22 filter and JSON output. Tell me whether path traversal was checked and whether src/ is clear. Answer in 4 short bullets. Do not modify any files.
