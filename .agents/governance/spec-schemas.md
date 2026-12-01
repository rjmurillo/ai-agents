---
type: governance
id: spec-schemas
status: active
version: 1.0.0
created: 2025-12-30
related:
  - ears-format.md
  - enhancement-PROJECT-PLAN.md
---

# Specification YAML Schema Definitions

The schema definitions for the 3-tier specification layer (Requirements, Design, and Tasks) have one owner: `src/claude/skills/spec/references/spec-schemas.md`, bundled with the `spec` skill so a plugin consumer receives it.

`src/claude/skills/spec/scripts/validate_spec_frontmatter.py` validates frontmatter against that owner, and `tests/skills/spec/test_validate_spec_frontmatter_conformance.py` fails when the validator enums differ from it.

Edit the schema in the owner file. This page carries no copy of it, so a copy cannot drift.
