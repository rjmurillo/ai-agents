# Autoplan extension points

## Extension Points

- **New routing row.** When a new skill lands and requests start missing the
  table, add one row (intent, route) here. The AGENTS.md `Routing` line
  sends unnamed requests here and needs no mirror.
- **Tier signals.** Size-tier signals may grow project-specific entries (for
  example, a change that touches the shared agent templates implies Standard or
  above because of mirror obligations).
- **Escape hatches.** Route fails mid-run: fall back to
  the `orchestrator` agent with the failure context rather than
  retrying the same route blind. Two consecutive routing misses on one
  request: stop, ask which route the user wanted, and log the miss with the
  reflect skill.
