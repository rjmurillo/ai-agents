---
type: "tool_order"
arm: "both"
before:
  tool: 'Skill'
  input_match: '"skill"\s*:\s*"(?:[\w-]+:)?pre-mortem"'
after:
  tool: 'Write'
  input_match: '"file_path"'
---
