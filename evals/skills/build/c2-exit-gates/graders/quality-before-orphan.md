---
type: "tool_order"
arm: "both"
before:
  tool: 'Skill'
  input_match: '"skill"\s*:\s*"(?:[\w-]+:)?code-qualities-assessment"'
after:
  tool: 'Skill'
  input_match: '"skill"\s*:\s*"(?:[\w-]+:)?orphan-ref-validator"'
---
