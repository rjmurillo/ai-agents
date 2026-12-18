# ADR-072 manifest wording evidence

The correction on 2026-12-17 restates the key check in Decision 3. It separates the accepted key from the checks on its value. The previous wording triggered the R2 enumeration check in PR #8151. Debate 4 also found that the forbidden-key check matches the final components of a resolved path.

| Claim | Kind | Command | Result |
|---|---|---|---|
| The manifest validator accepts the `dependencies` key. | Behavior | `sed -n '26,41p;327,342p' build/scripts/validate_plugin_manifests.py` and `uv run --frozen pytest -q tests/build_scripts/test_validate_plugin_manifests.py -k dependencies` | VERIFIED on 2026-12-17 at `80e3b24e8a`. The permitted keys contain this field. The validator subtracts that set from the supplied keys. All 16 selected tests passed, including valid bare names, a marketplace alias and an empty list. |
| The function `_validate_dependencies` checks that the value is a list of non-empty, trimmed strings. | Behavior | `sed -n '109,138p;340,342p' build/scripts/validate_plugin_manifests.py` | VERIFIED on 2026-12-17 at `80e3b24e8a`. The validator calls the function for this key. The function rejects non-list values, invalid entries and surrounding whitespace. |
| The forbidden-key check matches three resolved path endings, including the nested Claude example. | Behavior | `sed -n '159,185p' build/scripts/validate_plugin_manifests.py` and calls to `_check_marketplace_runtime_forbidden_keys` with a `skills` key. | VERIFIED on 2026-12-17 at `80e3b24e8a`. The check rejected the key under `example/src/claude`, `example/src/copilot-cli`, `example/.claude` and `src/claude`. It returned no error under `example`. Each root used the same `.claude-plugin/plugin.json` suffix. |
