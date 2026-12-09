# Security Review: security-review fold (ADR-131 Decision 2 item 5)

- **Date**: 2026-12-08
- **Reviewer**: the repository `security` agent, two rounds (round 2 read the guard evidence and the fixes)
- **Scope**: branch `refactor/fold-security-into-security-review`, canonical-source diff against merge base `efdcb043f` (163 `diff --git` entries; generated mirror trees left out), plus the Hermes and Copilot mirror trees read in the working tree.
- **Verdict**: PASS WITH FINDINGS. Critical 0, High 0, Medium 0, Low 3: LOW-002 and LOW-003 fixed in this PR, LOW-001 open.

## Checks that passed

- **CodeQL scanner-input guard.** `GUARDED_SCRIPT_DIR` in the `review` skill's `codeql_scanner_guard.py` is `skills/security-review/scripts/codeql`. The containment check `f"/{GUARDED_SCRIPT_DIR}/" in f"/{folded}/"` matches that directory under any parent. The only tracked file there is `invoke_codeql_scan.py`, which imports the standard library only and delegates to `.codeql/scripts`, already in `GUARDED_DIRS`. The `scan_*.py` CWE-78 scanner beside it stays unguarded, as it was under `security-scan`.
- **Path bootstraps.** The three threat-model scripts keep `parents[3] / "lib"`, which still resolves to `src/claude/lib`. `scan_vulnerabilities.py` imports from its own directory. The CodeQL wrapper finds the repository root with `git rev-parse`, so its one-level-deeper move changes nothing. The nine scanner and threat-model scripts moved byte for byte; the wrapper changed one comment line.
- **Command execution.** The `ptk_run` locator lines changed only the target string. The wrapper runs `subprocess.run` with an argument list and no shell. No new execution surface.
- **Suppression marker.** `scan_vulnerabilities.py` still matches `# security-scan: ignore CWE-NN`. The marker is a literal, not a skill name, so consumer suppressions keep working.
- **Baselines and guard corpus.** Every entry is a one-for-one re-key with the same count.
- **Agent prompt and reference text.** Path and name updates only. No new instruction-bearing text and no widened trust.

## Hermes

The scanner files (six `scan_*.py` scripts, `references/security-scan.md`, `references/vulnerability-patterns.md`) are in `excludedFiles` in `templates/platforms/hermes.yaml`, and the built `quality` pack omits them. Nine former `security-scan` references ship to Hermes for the first time.

Pinned guard: hermes-agent `63d0b94120027d487c9a5235b9ec64b696af1b26` (`hermesCommit`), with `tools/plugin_guard.py` and `tools/skills_guard.py` byte-identical to that commit. `scan_plugin(Path(p), source="local")`:

| Target | Verdict | Findings |
|---|---|---|
| `src/hermes/project-toolkit-quality` on this branch | safe | 50 medium, 7 low |
| the same pack at `0e61485e8` (main) | safe | 49 medium, 7 low |
| `.../skills/security-review` on this branch | safe | 3 medium, 1 low |

NOT RUN: `tests/e2e/test_hermes_plugin_smoke.py` (live Hermes install).

## Findings

| ID | Severity | Status | Finding | Fix |
|---|---|---|---|---|
| LOW-001 | Low (2/10) | Open | The Hermes `quality` pack's `references/rule-security.md` (line 29, bare `scan_vulnerabilities.py`; line 71, `references/security-scan.md`) and the `security-review` description name the CWE-78 scanner the pack omits. `drop_excluded_pointer_lines` in `build/scripts/hermes_packs.py` edits only `SKILL.md` bodies. The old pack had the same gap with the `security-scan` skill. | A Hermes-only description and a reference-aware pointer drop in the pack builder; outside this fold. |
| LOW-002 | Low (2/10) | Fixed | ADR-041 and `.project-toolkit/analysis/adr-041-review-caller-rules.md` named the `codeql-scan` skill scripts as guarded; the guard docstring cites that rules file as its list. | Both now name `skills/security-review/scripts/codeql/` (ADR-041 Amendment 2026-12-08). |
| LOW-003 | Low (2/10) | Fixed | ADR-115, the only record tying the Hermes `dangerous` rating to the two excluded files, cited the retired paths. | ADR-115 lines 63 and 135 name the `security-review` paths and the exclusion. |
