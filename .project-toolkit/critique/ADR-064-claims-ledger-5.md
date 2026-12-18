# ADR-064 packaging cross-reference evidence

This ledger covers the Related Decisions correction of 2026-12-17. The [amendment ledger](ADR-064-amendment-2026-12-15-claims-ledger.md) records the earlier evidence in rows 15 and 31.

| Claim | Kind | Command | Result |
|---|---|---|---|
| ADR-072 Decision 1 targets a meta-plugin with four required capability plugins. | Quote | `sed -n '191,206p' .project-toolkit/architecture/ADR-072-jtbd-plugin-architecture.md` | VERIFIED on 2026-12-17. The target lists dev-lifecycle, quality-gates, session-protocol and agent-team. The project-toolkit row says “meta-plugin that DEPENDS ON the above”. |
| The 2026-12-15 measurement used a separate core plugin and five opt-in packs. | Count | `sed -n '3p;35,40p' evals/reports/packaging-options-2026-12-15/report.md` | VERIFIED on 2026-12-17. The report calls the packs opt-in. Its packsfull row uses six plugins, one core and five packs. |
