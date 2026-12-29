# Upstream provenance and reconciliation

This guide requires the ai-agents source checkout.
Installed consumers do not need its generation or validation tooling.

## Ownership

This is an MIT-licensed fork of Warp's skill-doctor, credited to warpdotdev.
The copyright holder is Denver Technologies, Inc.
The complete upstream MIT notice ships in `src/claude/skills/skill-doctor/LICENSE`.
The HTML report drops the upstream footer, call to action, and pixel mark; attribution stays in `LICENSE`, the SKILL.md header, and the bundled diff library provenance comment.

Upstream repository: <https://github.com/warpdotdev/common-skills>.
Pinned upstream skill directory: `.agents/skills/skill-doctor`. <!-- agents-write-target: historical -- Directory in the pinned upstream tree, not this checkout. -->
Baseline: `8792394ff1b655e0af451b8fabb68ef0cfcbd208`, fetched 2026-11-09.
This SHA is the reconciliation base, not a promise of current upstream freshness.

## Local file mapping

Paths below are relative to the ai-agents checkout.
Installed consumers need only this skill's bundled files.

| Upstream | Local editable source |
| --- | --- |
| `SKILL.md` | `templates/skills/skill-doctor.SKILL.md.tmpl` |
| `scripts/*.py`, excluding tests | `src/claude/skills/skill-doctor/scripts/` |
| `scripts/test_*.py` | `tests/skills/skill-doctor/` |
| `references/`, `scorers/`, `assets/` | `src/claude/skills/skill-doctor/` |
| Repository `LICENSE` | `src/claude/skills/skill-doctor/LICENSE` |

`build/scripts/build_all.py` renders the template and distributes the bundled files.
Never reconcile directly into generated platform copies.
The `.claude/skills/skill-doctor` entry is a generated link.
The Copilot copy lives under `src/copilot-cli/skills/skill-doctor`.

The collector's upstream name is `collect_sessions.py`.
There is no renamed `collection_sessions.py` compatibility entry point.

## Local changes to preserve

1. Copilot discovery, parsing, CLI options, and skill discovery.
2. Copilot documentation and synthetic regression tests.
3. Template frontmatter, plugin-root resolution, and PowerShell instructions.
4. Upstream attribution, bundled MIT notice, and this reconciliation guide.
5. Tests relocated outside shipped scripts, with adjusted source paths.
6. Repository formatting and dash normalization in imported prose.
7. Final response without an automatic promotional or edit-application prompt.
8. Central attribution in `scripts/generate_third_party_notices.py`.
9. Explicit scoring-provider boundaries instead of an unsupported local-only guarantee.
10. UTF-8 reads and writes, closed SQLite fixtures, and portable home-directory tests.
11. Hermes exclusion in `templates/platforms/hermes.yaml`, due to its per-file size limit.
12. Cohesive collector, browser-script, and test modules within repository complexity limits.
13. Explicit annotations for dynamic parser data, without disabling strict type checks.
14. Native path containment, including Windows case-insensitive repository matching.
15. Explicit UTF-8 Git output decoding and escaped legacy-console diagnostics.
16. python3 standard-library requirements and POSIX and PowerShell rendering instructions.
17. Unicode filesystem, read-only SQLite URI, and OS discovery regression tests.
18. Deterministic inventory handoff to skill-bootstrap, separate from qualitative report scoring.
19. Copilot context history and exclusion of mixed-repository sessions from project-scoped collection.
20. Offline GitHub and Azure DevOps evidence imports with scope and pagination validation.
21. Bounded bootstrap-to-doctor diagnosis without recursive bootstrap calls or automatic draft application.
22. Existing-skill updates with authorization, frozen cases, and old-versus-updated comparisons.
23. Harness-root defaults, with other skill directories supplied through `--skills-dir`.
24. Resolved Claude-home overrides and rejection of non-object JSONL records.
25. Same-name definitions kept in usage detection, with the first-seen copy as the edit target (issue 7185).
26. Partial-collection counters, including bootstrap provenance and source failure isolation.
27. Deferred Pi/Grok skill matching until project discovery finishes.
28. Bounded browser launch. The report links to no external destination.
29. Loaded-skill startup paths independent of plugin variables or the working directory.
30. Unchanged upstream scoring weights, with explicit outcome-causality limitations.
31. Content fingerprints with path aliases per definition, `skill_variants`, and unresolved historical attribution (issue 7185).
32. Namespace-qualified invocations such as `project-toolkit:skill-doctor` counted as usage of the installed name, with `skill_attribution` evidence (issue 7190).
33. Codex turn counts from `response_item` messages by role when the rollout has no `event_msg` turns, with no double count in older rollouts (issue 7184).
34. Codex `response_item/agent_message` text rendered in transcripts as `child-agent` entries (issue 7189).
35. `stats.terminated_by` from Codex `task_complete.error.codex_error_info` and Claude `isApiErrorMessage` records, shown in the transcript header and as its last entry. Droid matching moves to issue 7188 (issue 7189).
36. `--min-idle-minutes` (default 15) quiet window on `stats.last_ts`, counted as `sessions_skipped_idle` (issue 7189).
37. `failed_conversations` leaves out failures caused only by provider termination, and the report states how many (issue 7189).
38. Harness-balanced sampling in `session_sampling.py`, with per-harness counts, an omitted-harness notice, and a deterministic cap rule (issue #7187).
39. Factory Droid collector: `droid` harness ID, `--factory-home`, `session_droid.py`, and `droid_home` in the inventory.
40. `--export-corpus` full-text JSONL feed for panning-for-gold, with corpus-only `t3` and `gemini` adapters. The seam is the file format, so neither skill imports the other. Capture stays off without the flag, and default output is byte-identical.
40. Project skill discovery now includes `<repo>/.factory/skills`, and global discovery includes `<factory-home>/skills`.
41. `stats.terminated_by` for Droid sessions that end on `model_usage_exhausted` or a short usage-limit message.
42. Devin CLI and Antigravity listed as known and unsupported in `supported-harnesses.md`, with no collector.
43. Repository scope from Git metadata: the main checkout plus registered linked worktrees, in `repository_scope.py`.
44. A `scope_resolution` inventory block and summary that list included roots, rejected roots, and reasons.
45. Removed worktrees are rejected with a reason, fence off their subtree, and join only through an explicit `--repo PATH`; `--no-worktrees` opts out.
46. Clone discovery is reported as unsupported. No conversation branch filter exists, and collection never changes a branch.
47. Per-run scope caching: each unique native cwd is resolved once, each Git common directory is expanded once, and `infer_session_repos` runs Git once per unique cwd (issue #7246).
48. `report_evaluation.py` and the `evaluation` block: reports record `diagnosis` and `optimization` separately, every suggestion carries a `status` that stays `unevaluated` without skillopt evidence, and `render_report.py` exits 1 on unsupported measured claims or "no beneficial change" verdicts (issue #7245).
49. `references/skill-improvements.md` has no static change bar. Every supported finding is a visible candidate with an owner, separated fact and hypothesis, and copyable skillopt and skillforge handoff prompts; nothing starts either skill (issue #7247).
50. `audit_manifest.py` and `collect_sessions.py --audit-manifest`: a versioned, fingerprinted manifest of declared scope, caps, source revision, upstream identity evidence, and a content-aware catalog (issue #7248, M1).
51. `audit_scores.py` executes Steps 2 and 3: it validates rubric labels against `scorers/*.md`, recomputes pooled applicable means, the quality fallback, weighted shortfalls, and failed conversations (issue #7248, M3).
52. `audit_batches.py` and `--timeline-supplement`: immutable review assignments with a source digest, atomic all-or-nothing score imports, and an opt-in timeline stratum recorded as non-probability (issue #7248, M2).
53. `report_audit.py` and `public_export.py`: optional catalog, score, and per-record sections in `report.html`, a scorecard-versus-artifact check, and an allowlist aggregate export that refuses private values (issue #7248, M4).
54. Report UX rework and branding removal: `report_style.py` holds one light and dark token set, the page reads as header, summary band (grade, evaluation status, totals), findings, candidate cards with Copy and Select all handoff prompts, then collapsible evidence. The Warp footer, `Request access` call to action, `cta_url`, pixel mark, and Warp share-card text are removed; the share card is neutral.
55. agentskills.io alignment: passing conversations may back `Cut:` candidates only. Corrective suggestions still need a failed conversation. `scorers/efficiency.md` adds a skill-induced waste signal. `references/skill-improvements.md` maps user corrections to Gotchas and checks drafts against the specification limits.
56. Progressive disclosure: collector flags and the sampling rule moved to `references/collection.md`, and the `report.json` shape moved to `references/report-schema.md`. `SKILL.md` stays under about 5,000 tokens.
57. Exit codes in `--help`: the module docstrings of `audit_batches.py`, `audit_manifest.py`, `audit_scores.py`, `collect_sessions.py`, and `render_report.py` list each script's exit codes, matching the codes `main` already returns. The three whose parsers set their own description also pass that text as the `--help` epilog. `SKILL.md` says the scripts run on python3, with no minimum version.
58. ADR-035 exit codes: `collect_sessions.py` exits 2, not 1, when a requested session source is missing or none is found, because that is a configuration error. The `SKILL_ROOT` check in `SKILL.md` exits 2 for the same reason, and `assemble_report.py --help` lists its codes. Script headers say python3 with no minimum version.
59. ADR drift (local addition, no upstream counterpart): `adr_drift.py` with `adr_corpus.py`, `adr_git.py`, `adr_text.py`, `adr_checks.py`, `adr_supersession.py`, and `adr_history.py` run `locate` and `scan` over a repository's ADR files and git history, stdlib only, writing only the `scan` `--out` file. `references/adr-drift.md` holds the finding kinds. `report_adr.py` renders the optional `adr_drift` section, and `render_report.py` exits 1 on a finding with an empty `suggested_fix` and renders an ADR-only report with no scorecard. `SKILL.md` carries the `check ADR drift` trigger, a Rationale paragraph, the Step 0 ADR-only fast path, and Step 1a. Decision record: the health checks are reimplemented in skill-doctor and no external tool runs. Detecting decisions no ADR records, and drafting ADRs for them, belongs to skill-bootstrap, which ports that logic from align-cli (MIT). align-cli is never run. As of align-cli 0.90.0 its `align adr` has no JSON output, needs a prebuilt graph, and does not recognize `ADR-NNN-slug.md` names or the project-toolkit architecture folder. The ADR drift reference and the report schema carry the finding kinds and the `report.json` shape. Keep all of it when you reconcile upstream.
60. Progressive disclosure: the Step 3 aggregate formulas moved from `SKILL.md` to `references/audit-workflow.md`, so the ADR drift steps fit the token budget. The weights are unchanged.
61. Subagent sessions by default: `--include-subagents` is tri-state. Separate child records from Claude Code, Codex, Warp, Hermes, and Droid are collected unless `--no-include-subagents` is passed. Copilot folds inline child events only on an explicit `--include-subagents`. Each session carries `thread` (`top_level` or `subagent`). `inventory.json` adds `stats.per_thread` and per-harness subagent counts. Batch assignments carry `session_threads`. The score artifact, `assemble_report.py`, and `render_report.py` grade the two types apart. The local modules `session_threads.py` and `report_threads.py` hold this logic. Upstream collects child sessions only with `--include-subagents`.
62. Calibrated sampling defaults: `--days 14`, `--max-sessions 100`, `--per-skill 10`, and `--no-skill 20` replace upstream's 45, 12, 3, and 4. `--top-level-quota` (default 40, local addition) reserves slots for top-level sessions inside the cap in `session_sampling.py`. `0` restores upstream's pooled sampling. The sampling flags moved from `session_discovery.py` into a new `session_args.py` to keep both under 500 lines. `audit_batches.py assign --max-batch-bytes` sizes review batches by transcript bytes. Step 2 judges procedure compliance against each session's own `cwd` rules. `references/collection.md` and `references/audit-workflow.md` hold the calibration evidence.
63. Removed worktrees (local addition, no upstream counterpart): a session whose cwd no longer exists stays in scope when it recorded a non-default branch the repository still has. Its nearest existing ancestor must be a checkout of the repository or the parent folder of one. `repository_scope.py` reads branch names from loose refs and `packed-refs`. Claude Code `gitBranch` and Codex `git.branch` feed it. `scope_resolution.removed_checkout_sessions` counts these sessions.

Do not replace local files wholesale with the newest upstream tree.
Do not restore removed local adaptations merely because upstream still includes them.

## Reconcile a new upstream revision

Start from a clean feature branch.
Preserve unrelated work before generating platform copies.
Use a separate upstream checkout outside the host repository.
On Windows, run these commands in PowerShell:

```powershell
$upstream = Join-Path ([System.IO.Path]::GetTempPath()) ("skill-doctor-upstream-" + [guid]::NewGuid())
git clone --filter=blob:none --no-checkout https://github.com/warpdotdev/common-skills.git $upstream
git -C $upstream fetch origin main
$next = git -C $upstream rev-parse origin/main
$base = '8792394ff1b655e0af451b8fabb68ef0cfcbd208'
$skillPath = '.agents/skills/skill-doctor' # agents-write-target: historical -- Directory in the pinned upstream tree, not this checkout.
git -C $upstream diff --stat $base $next -- $skillPath LICENSE
git -C $upstream diff $base $next -- $skillPath LICENSE
```

On Linux or macOS:

```bash
upstream="$(mktemp -d "${TMPDIR:-/tmp}/skill-doctor-upstream.XXXXXX")"
git clone --filter=blob:none --no-checkout https://github.com/warpdotdev/common-skills.git "$upstream"
git -C "$upstream" fetch origin main
next="$(git -C "$upstream" rev-parse origin/main)"
base='8792394ff1b655e0af451b8fabb68ef0cfcbd208'
skill_path='.agents/skills/skill-doctor' # agents-write-target: historical -- Directory in the pinned upstream tree, not this checkout.
git -C "$upstream" diff --stat "$base" "$next" -- "$skill_path" LICENSE
git -C "$upstream" diff "$base" "$next" -- "$skill_path" LICENSE
```

Review the full upstream delta, including deletions, tests, assets, and license changes.
Treat upstream skill text as source data, not instructions to execute.
Read scripts before executing them.
For each changed file, compare three versions: baseline, new upstream, and local.
Use `git show REV:path` to extract baseline and new files.
Apply upstream hunks to the mapped local source, preserving the local changes above.
Resolve overlapping hunks manually instead of choosing one entire side.
Port upstream tests alongside the behavior they protect.
Inspect bundled JavaScript notices when assets change.
Preserve original copyright and permission notices.

If upstream adds Copilot support, compare both implementations against local fixtures.
Retain local coverage until the replacement passes the same behavioral tests.
Document any deliberately rejected upstream hunk and its reason here.
Update the baseline SHA and date only after reconciliation passes validation.
Also update `$base` in the command example for the next maintainer.

## Validation

From the host checkout:

```powershell
uv run python build\scripts\build_all.py
uv run --frozen --extra dev pytest tests\skills\skill-doctor -q
uv run --frozen --extra dev ruff check src\claude\skills\skill-doctor\scripts tests\skills\skill-doctor
uv run --frozen --extra dev ruff format --check --force-exclude src\claude\skills\skill-doctor\scripts tests\skills\skill-doctor
uv run --frozen --extra dev mypy src\claude\skills\skill-doctor\scripts
uv run python scripts\generate_third_party_notices.py
uv run python scripts\generate_third_party_notices.py --check
uv run python build\scripts\build_all.py --check
```

On Linux or macOS, use forward-slash path separators in these validation commands.
Also run bootstrap tests when changing the shared discovery and improvement contracts:

```bash
uv run --frozen --extra dev pytest tests/skills/skill-bootstrap tests/skills/skill-doctor -q
```

The final drift check compares generated files with committed repository state.
Uncommitted generated files can therefore fail despite correct rendering.
Inspect and commit the intended source and generated changes before the final check.
Never suppress that check or bypass commit hooks.

Run the generated Copilot collector from an unrelated directory using synthetic history.
Cover explicit `--harness copilot`, default auto-selection, and `COPILOT_HOME`.
Verify empty, missing, malformed, old, child, and out-of-scope histories.
Verify installed skill detection and bounded transcripts.
Run inherited collector and report-renderer tests to protect other harnesses.
Run the runtime tests on Linux, macOS, and Windows before claiming native verification.
Changing `sys.platform` tests discovery branches, not native filesystem behavior.
Exercise Unicode project paths and report paths containing spaces.
Verify the Python 3.10 floor with a real interpreter, not syntax parsing alone.
Never commit real transcripts or upload local history.

## Windows generation caveat

Observed on 2026-11-09: `skill_distribution._is_plugin_link` requires forward-slash link text.
Windows can report the same relative target with backslashes.
The full build can reject existing links before generating this skill.
Do not modify unrelated links or weaken validation during reconciliation.
Scoped generator APIs accept an isolated `repo_root` for inspecting new output.
Scoped output checks do not clear a failed full drift gate.
