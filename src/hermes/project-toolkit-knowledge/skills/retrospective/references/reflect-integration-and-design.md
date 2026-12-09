# Integration, Design Decisions, Extension Points (Detailed)

`reflect.md` points here for session and project memory integration,
design-decision rationale, extension points, related skills, and the
commit convention for skill observation updates.

## Integration

### With Session Protocol

Run reflection at session end as part of retrospective:

```text
## Session End Checklist
- [ ] Update the per-issue handoff
- [ ] Run skill reflection (if skills were used)
- [ ] Save approved observations in project memory
- [ ] Commit changes
```

### With Memory Skill

Use `memory` to find and save observations in the authorized project scope.
The repository search example uses an existing Markdown sidecar.

```bash
# Search skill sidecar learnings
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/memory/scripts/search_memory.py "github-observations constraints"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )

# Read specific skill sidecar
Read .serena/memories/github/github-observations.md
```

### With Serena in an Existing Checkout

When the selected project corpus uses Serena:

> Serena writes to the checkout active at server start, not your current
> directory. In a linked git worktree, or when you cannot tell, do not call
> Serena memory mutation tools. Make the same change to this checkout's
> `.serena/memories/` files, or return it to the parent session
> (`universal.md` MUST NOT 11, issue #5061).

```text
mcp__serena__read_memory(memory_file_name="github/github-observations")
mcp__serena__write_memory(memory_file_name="github/github-observations", memory_content="...")
```

## Design Decisions

### Agent Sidecar Naming: `{skill-name}-observations.md`

**Decision**: Skill memories follow the ADR-007 sidecar pattern (e.g., `github-observations.md`).

**Rationale**:

- **ADR-007 Alignment**: Reuses the agent sidecar convention instead of inventing a parallel structure
- **ADR-017 Compliance**: Keeps `{domain}-{description}` format while making "skill-sidecar" explicit
- **Discovery**: Sidecars are now referenced in `memory-index.md`, preventing orphaned learnings
- **Single record**: Update the existing observations in the selected project store.

**Migration**: Rename `{skill}-observations.md` (or legacy `skill-{name}.md`) to `{skill}-observations.md` and update index references.

### Relationship to `curating-memories.md`

- `curating-memories.md` (a reference of the `memory` skill) = general-purpose maintenance of any memory artifact (linking, pruning, marking obsolete).
- `reflect` = targeted retrospective that feeds those artifacts with new learnings.
- When a sidecar accumulates conflicting guidance, route the file to the `memory` skill's `curating-memories.md` reference for cleanup.

### Durable Continuity Integration

- Add "Run skill reflection if ≥3 distinct skills used" to the optional Session End checklist.
- Manual sidecar edits are self-recording in Git; preserve non-obvious rationale in the commit or PR.
- Invoke reflect immediately after the Stop hook highlights high-confidence learnings so the sidecar is durable before the session ends.

## Extension Points

1. **Curating memories**: route conflicting or stale learnings to the `memory` skill's `curating-memories.md` reference for consolidation.
2. **Memory skill**: use `memory` skill for search/recall before proposing redundant learnings.
3. **Git and PR history**: preserve non-obvious rationale for manual sidecar edits in the change that carries them.

## Related

| Skill | Relationship |
|-------|--------------|
| `memory` | Skill memories are part of Tier 1 |
| `memory` (references/curating-memories.md) | For maintaining/pruning skill memories |
| `retrospective` | Full session retrospective (this is mini version) |

## Commit Convention

When committing skill observation updates:

```text
chore(memory): update {skill-name} skill sidecar learnings (session {N})

- Added {count} constraints (HIGH confidence)
- Added {count} preferences (MED confidence)
- Added {count} edge cases (MED confidence)
- Added {count} notes (LOW confidence)

Session: {session-id}
```
