# ADR-072 manifest path example

Decision 3 uses a tracked manifest to illustrate the suffix rule. The [previous ledger](ADR-072-claims-ledger-4.md) records the nested case.

| Claim | Kind | Command | Result |
|---|---|---|---|
| Git tracks `src/claude/.claude-plugin/plugin.json`. | Path | `git ls-files --error-unmatch src/claude/.claude-plugin/plugin.json` | VERIFIED at `5a9188aa1e` on 2026-12-17. The command returned that path. |
| One suffix in `_is_repo_marketplace_manifest` is `src/claude/.claude-plugin/plugin.json`. | Behavior | `sed -n '159,182p' build/scripts/validate_plugin_manifests.py` and calls to the function with the tracked path and a nested copy. | VERIFIED at `5a9188aa1e` on 2026-12-17. The second pattern matches those four final components. Both paths matched. A root named `example` without the two components `src/claude` did not match. |
