# Audit Mode

The `technical-writing` skill loads this reference when you review or audit a page.

When asked to review or audit a page, do not rewrite it unasked.
Check for [negative contrast](prose-patterns.md#negative-contrast)
by hand, even when prose lint finds nothing. Look for trailing `, not ...`.
A contrast can be accurate and still be rhetorical. Flag it as `polish` when
exact, direct wording keeps every fact. State the result and any separate step.

Leave clear exclusions, prerequisites, and warnings as written when the
negative itself states a restriction.
"Do not X until Y" sets a prerequisite. It does not require X afterward.

Return findings:

| Field | Content |
|-------|---------|
| Location | `file:line` |
| Rule | The reference and rule it breaks, or the site convention |
| Severity | `fix` (wrong, broken, or misleading) or `polish` (style) |
| Change | The exact replacement text |

Verify a finding before you report it: open the link target, read the code the
sentence describes, run the sample when it is safe to run. Report the count of each severity, and say
plainly when a page needs no change.

## Unified Precedence

1. The target repository's own style guide and existing pages.
2. The matching site profile.
3. The primary stylebook.
4. This skill's base rules (prose patterns, common issues, cross-referencing).
5. The secondary stylebook, for its named constraint only.

No layer may change a fact. When the target uses title-case headings, callout
components, or a fixed separator character, follow the target.

## Extension Points

- **New site profile.** Add `site-profiles/<site>/site-conventions.md`
  with a detection rule in its first paragraph, then add its row to step 1 of the Process.
- **New stylebook.** Add `stylebooks/<name>.md`, a row in the
  stylebook selection matrix, and its source in the provenance file.
