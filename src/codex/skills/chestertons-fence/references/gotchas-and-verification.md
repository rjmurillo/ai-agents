# Chesterton's Fence gotchas and verification

## Gotchas

- A file a build step mirrored or moved has a newer add commit at its current path. Without `--follow`, `--diff-filter=A` returns that copy.
- `git log -S` searches every path, so the oldest hit can be a doc that quoted the text. Confirm with `git show` that it adds the target to this file or its earlier path.
- Fetched PR refs hold pre-squash commits. Cite commits on the default branch unless asked about the PR branch.

## Verification

- [ ] The Step 2 checker passed, or the report lists every unresolved candidate.
- [ ] Investigation ran for the target before any change proposal was made.
- [ ] Origin commit, recent changes, related ADRs, and dependents were gathered (or explicitly recorded as none found).
- [ ] The resulting report (template-based or inline fallback) is attached to the change proposal or the ADR Prior Art Investigation section.
