# Axis selection reference

Detail for Process steps 4 and 4b of the `review` skill. `select_axes.py`, in this
skill's own script directory, is the source of truth for which Stage-2 axes run;
this file explains its inputs, its output, and the rules behind the mapping.
`python3 <select_axes.py> --help` prints the same flag list.

This directory is not `references/`. `/review` discovers its canonical axis set by
globbing `references/*.md`, so a non-axis document placed there would enroll a
phantom axis.

## Enrolling an axis

Discovery is a runtime glob, so a new `references/{role}.md` file adds the
axis to `canonical_candidates` with no change to `select_axes.py`. However,
selection in risk mode depends on `_RISK_TABLE` and `_EFFECT_TABLE`, which
hard-code every axis that can be selected. A new axis that appears only in
`canonical_candidates` but not in either table will show as `skipped` on every
normally classified run.

What enrollment costs therefore depends on how the axis is meant to be reached.
An axis intended for risk mode needs the prompt file and a `_RISK_TABLE` or
`_EFFECT_TABLE` entry. An axis intended to be reachable only through `--deep`
or `--pin` needs the prompt file alone: both routes select straight from
`canonical_candidates`, so `skipped` on a classified run is the intended
result, and no unrelated risk rule is invented to force one.
`tests/skills/review/test_select_axes_enrollment.py::TestDeepOnlyAxisNeedsNoTableEntry`
holds that route open.

Either way, finish with a prose update: the axis names and counts stated in
SKILL.md document the directory rather than drive it, and
`tests/skills/review/test_select_axes_contract.py::TestSkillCountClaimsMatchTheCode`
reds when they drift.

## Inputs

| Flag | Meaning |
|------|---------|
| `--changed-path PATH` | One path from the verified three-dot diff collected in Process step 1. Repeatable. Pass the real diff, never a guess: an unverified path list selects the wrong axes. |
| `--effect NAME` | One diff effect read from the diff body, where no path glob can see it. Repeatable. Declare every effect that applies. |
| `--pin AXIS` | One caller-pinned always-on axis, canonical or local. Repeatable. |
| `--deep` | Explicit deep review: select every canonical axis regardless of risk, and each local axis whose scanner reads a changed file. |
| `--references-dir DIR` | Override the canonical axis directory. Defaults to `references/` next to the script, which resolves in both the source project and a vendored plugin install. |

### Diff-effect vocabulary

`error-handling`, `type-change`, `public-api`, `integration-point`,
`new-code-path`, `dependency-change`, `agent-behavior`, `decision-record`,
`comments-or-docstrings`, `command-execution`, `untrusted-input`,
`artifact-or-rollback`.

Declare `error-handling` also for a new guard (a check that rejects, stops, or
filters), a new or changed fallback, a read with a missing filter, or a lost
transaction. The `qa` axis owns those checks, and this effect selects it.

An effect outside this list fails closed rather than being ignored, so a typo
costs every canonical axis instead of silently selecting nothing.

## Output

JSON on stdout:

| Field | Meaning |
|-------|---------|
| `canonical_selected` | Axes to dispatch as subagents, each loading `references/{stem}.md` as its prompt. Process step 4 of SKILL.md carries the dispatch form for the harness you are running; this file names the field, not the syntax. Contains `analyst` whenever `references/analyst.md` exists; if that prompt is absent, `analyst` is reported in `unresolved_axes` and the run fails closed instead. |
| `local_selected` | Local-only axes to run by name in Process step 1c of SKILL.md, before any model axis. Never overlaps `canonical_selected`. |
| `selection_reasons` | Per axis, why it was selected: the risk categories, the effects, `always-on`, `caller-pinned`, `deep review`, or `fail-closed`. |
| `skipped` | Per unselected axis, the skip reason. Copy it into the output table verbatim. A skipped axis is never PASS. |
| `unresolved_axes` | Axes a matched risk category or diff effect demanded that have no `references/{stem}.md` prompt to load. Non-empty sets `fail_closed`. Report each as UNKNOWN; an axis the change demanded is never silently absent from both `canonical_selected` and `skipped`. |
| `fail_closed` | True when the change could not be classified, or `unresolved_axes` is non-empty. Every canonical candidate is selected; local axes narrow to scanner reads unless no usable path was passed. Intended behavior, not an error. |
| `matched_categories`, `unclassified_paths`, `unknown_effects` | The classification evidence behind the fields above. |

Exit codes: `0` a selection was emitted; `2` config error (an unknown pinned
axis name, or the references directory is missing or empty).

An incomplete prompt set widens the review rather than narrowing it: a demanded
axis with no prompt cannot be dispatched, so the selector reports it and runs
every canonical candidate instead of quietly reviewing less than the change
warrants.

## Risk categories

Additive: one change can match several categories, and every matched category
contributes its axes. A `sol-loop-run-logs` path is the one exception: it
matches no other category.

| Category | Matches | Canonical axes | Local axes |
|----------|---------|----------------|------------|
| `tests-or-fixtures` | a whole `tests/` or `fixtures/` path segment, a `test_*` or `test.*` filename, or a `.test.`, `.tests.`, `.spec.`, `_test.`, `_tests.`, or `_spec.` name segment whatever suffix follows | `qa` | |
| `auth-secrets-execution` | a whole path word of `auth`, `authn`, `authz`, `oauth`, `secret(s)`, `credential(s)`, `password(s)`, `token(s)`, `permission(s)`, a word starting `sanitiz` or `crypto`, or a `.env*` file | `security` | |
| `dependencies` | a dependency manifest or lockfile (`pyproject.toml`, `uv.lock`, `package.json`, `*.csproj`, `*.psd1`, `go.mod`, `requirements*.txt`, and peers) | `security`, `devops` | |
| `ci-deploy-artifacts` | `.github/workflows/`, `.github/actions/`, a `lefthook`, `Dockerfile`, `docker-compose`, `deploy.*`, or `release.yml` file, a `*.tf`/`*.tfvars` file, or a `deploy/` or `release/` directory | `devops`, `security` | |
| `types-or-public-api` | a `*.d.ts` or `*.proto` file, a whole `schemas/` or `interfaces/` path segment, or a whole basename of `types`, `api`, `models`, `schema`, `protocols`, or `interfaces` carrying any supported source suffix (`types.go` and `models.ts` count; `prototypes.py` does not) | `architect` | |
| `agent-artifacts` | a file named `SKILL.md`, or a whole path segment of `skills/`, `agents/`, `hooks/`, `prompts/`, or `commands/` | `agent-safety` | |
| `decision-records` | an `ADR-*` file, or a whole `architecture/` or `decisions/` path segment | `decision-rigor` | |
| `roadmap-or-spec-docs` | a whole `roadmap/`, `planning/`, or `specs/` path segment | `roadmap` | |
| `docs-and-instructions` | `*.md` | | `doc-accuracy` |
| `legal-notices` | a whole basename of `LICENSE`, `NOTICE`, `COPYING`, or `THIRD-PARTY-NOTICES`, bare or with a `.md` or `.txt` suffix, at any depth | | |
| `sol-loop-run-logs` | a file directly under `metrics/sol-loop/` in the default artifact root, with the name the sol-loop skill writes: `<timestamp>-<branch>-r<round>-<status>.json`, or that name with a `-<n>` suffix | | |
| `executable-code` | a source file in a supported language | `code-quality` | `code-qualities-assessment`, `taste-lints`, each only where its own scanner reads the file |
| `toolkit-governance` | a file at least one golden-principle rule can fire on: `.sh` or `.bash` anywhere (GP-001), `SKILL.md` under `.claude/skills/` (GP-003), `.md` under `.claude/agents/` except `CLAUDE.md` (GP-004), or `.yml`/`.yaml` under `.github/workflows/` (GP-005, GP-006) | | `golden-principles` |

`docs-and-instructions` routes to the `doc-accuracy` axis, which the
`technical-writing` skill runs (`references/doc-accuracy.md`) to verify
documentation claims against the code they describe. A docs-only change still
runs far fewer axes than a code change: `spec-compliance`, the always-on
`analyst`, and `doc-accuracy`, which is the "low-risk changes run fewer axes"
case, 2 Stage-2 axes instead of 15.

`legal-notices` claims no axis on purpose. A license or notice file is verbatim
legal text with no behavior and no claim a scanner can check, so it classifies
without failing the run closed (issue #7280). A legal-only change runs the
always-on axes alone, except that a `.md` variant such as `LICENSE.md` also
matches `docs-and-instructions` and adds `doc-accuracy`. Beside other files a
legal file adds nothing to their selection.
A path like `LICENSE-extra.bin` or `licenses/MIT` matches no whole basename
above and still fails closed.

`sol-loop-run-logs` claims no axis either. The sol-loop skill commits one run
file per round, and that record failed every such branch closed (issue #8125).
A run file adds nothing to a risk-mode selection. Its filename carries the
branch name, so a word such as `security` there routes no axis, and it does not
count as prose beside code. `--deep` and fail-closed runs still count it. Any
other file in that directory, and a run file under a custom
`AI_AGENTS_ARTIFACT_ROOT`, is judged by the other rows and fails closed when
none matches.
The selector sees a path, not an operation. sol-loop counts its rounds from
these files, so pass `--effect agent-behavior` for a diff that edits or deletes
an existing one.

## Doc-accuracy for prose beside code

Two rules route `doc-accuracy` beyond the `docs-and-instructions` row, because
prose can drift from the code changed beside it (`doc_accuracy.py --same-pr`).
Neither rule counts a `sol-loop-run-logs` path:

- **Combination.** Any changed prose path it reads (`.md`, `.mdx`, `.tmpl`,
  `.json`, `.yaml`, `.yml`) plus any changed code path selects it, with the reason
  `prose-and-code`. A `.tmpl` or `.yaml` file matches no risk row alone.
- **Effect.** The `comments-or-docstrings` effect selects it too. It names no
  path, so the scanner filter asks whether it reads any changed path.

## Local axes are limited by their scanner

A local axis is one scanner, and a scanner reads only the files its own source
accepts. Selecting an axis for a file its scanner skips produces a scan over
zero files, which the verdict adapter reports as UNKNOWN, so the axis can never
reach PASS. The risk rows are coarser than the scanners behind them, so a
routed local axis is dropped unless some changed file is one its scanner reads,
and its skip reason says so.

| Local axis | Reads |
|---|---|
| `code-qualities-assessment` | the suffixes in `assess.py`'s language map, matched case-insensitively. Includes PowerShell `.ps1`, `.psm1`, `.psd1`; no `.ps1xml`, shell, Rust, or Ruby. |
| `taste-lints` | the suffixes in `taste_lints.py`'s scannable set, matched case-sensitively. No TypeScript, JavaScript, C#, Go, Rust, Ruby, or Java. |
| `doc-accuracy` | the files `doc_accuracy.py --same-pr` reads, matched case-sensitively: `.md`, `.mdx`, `.tmpl`, `.json`, `.yaml`, `.yml`, and Python (`.py`) for docstrings and comments. `/review` always runs it with `--same-pr`, so a Python-only diff is a real scan, not an empty one. |
| `golden-principles` | what `scan_principles._is_applicable` accepts, which compares `SKILL.md`, `CLAUDE.md`, and its suffixes literally rather than lowercased. |

Two consequences worth knowing. A `.rs` or `.rb` change selects no local axis
at all, because neither scanner scores it; the canonical `code-quality`
subagent still reviews it. A `.txt`, `.rst`, or `.mdx` change (other than a
`legal-notices` file such as `LICENSE.txt`) is not classified
at all, so the run fails closed onto every canonical axis rather than handing
the file to a scanner that would not open it.

`--deep` narrows by scanner reads alone. It routes no axis by category, so a
local axis runs when its scanner reads any changed file, and is skipped with
the same reason otherwise. A PowerShell-only change therefore skips
`code-qualities-assessment` and `golden-principles` instead of reporting an
UNKNOWN that no review can clear. Every canonical axis still runs. A
fail-closed run narrows the same way, deep or not (issue #7031). Failing
closed on an unclassified path, an unknown effect, or a missing prompt does
not make the verified path list untrustworthy, and only the
`comments-or-docstrings` effect routes a local axis. Without the narrowing, a change whose only unclassified path was
`src/cursor/rules/python.mdc` ran `golden-principles` over zero files and
could never reach PASS. A run with no usable path keeps all four local axes.
A `--pin` also overrides the narrowing: a caller who names the axis gets it.

The narrowing trusts the path list, so pass only the verified diff paths. A
caller who cannot list the changed paths with confidence passes none. An
empty list fails closed, and all four local axes run over the real diff. A
partial list would skip a scanner that the missing files needed.

PowerShell module parts (`.ps1`, `.psm1`, `.psd1` manifests, `.ps1xml`
format and type files) all classify as executable code, so a module change
does not fail closed. The canonical `code-quality` axis reviews them. A
`.psd1` manifest also routes as a dependency manifest, like a `.csproj`,
because it declares `RequiredModules` and `RequiredAssemblies`. No local
scanner reads `.psd1` or `.ps1xml`.

A local axis skipped this way is not PASS and gets no marker row. In its
Summary cell, name the language-native checks that covered those files, such
as PSScriptAnalyzer and Pester for PowerShell or shellcheck for shell. If no
such check ran, write `none run`. That note is evidence for the reader, not a
verdict.

`golden-principles` is scoped to toolkit artifacts because that is the surface
its GP rules govern; a clean result elsewhere means no rule applied, not that
design was reviewed.

Every category above matches whole path segments and whole filenames, for the
same reason `auth-secrets-execution` matches whole path words. Bare substrings
failed in both directions at once. `skill.md` inside
`req-019-autoplan-router-skill.md` selected `agent-safety` and
`golden-principles` on a requirements document (5 such files in the corpus
below), while `/skills/` with its leading slash could not match a repo-root
`skills/` directory at all, so an agent artifact in the vendored plugin layout
skipped `agent-safety` silently. Segment matching drops those 5 and keeps every
real `SKILL.md`.

The same shape reached four more categories, and there the under-fire is the
one that costs coverage, because the path still classifies as something else,
so `fail_closed` stays false and the missing axis reads as a deliberate skip:

- `Button.test.tsx` and `router.spec.js` matched no `(name, extension)` pair,
  classified as `executable-code` alone, and skipped the required `qa` axis.
- `fixtures/sample.json` at the repository root matched neither `/fixtures/`
  nor any suffix, classified as nothing, and paid for a full fail-closed review.
- `src/prototypes.py` contains the substring `types.py` and selected
  `architect`; `src/types.go` matched no pair and skipped it.
- `roadmap/plan.md`, `planning/work.md`, and `decisions/record.md` needed a
  leading slash, so `docs-and-instructions` claimed each one and `roadmap` or
  `decision-rigor` never ran.

## Corpus

Counts on this page are measured over the tracked files at this branch's HEAD:
`git ls-tree -r -z --name-only HEAD` returns 9589 paths. A count is a
measurement of one commit, so re-run it rather than carrying the number
forward.

`dependencies` routes to `security` and `devops`, not `architect`. The issue
row reads "dependency and security review": `security` covers the supply-chain
half and `devops` owns build and dependency wiring here. A manifest bump does
not change a public interface, so pulling in `architect` would add an axis with
nothing in the diff to review.

## Diff-effect mapping

| Effect | Canonical axes | Local axes |
|--------|----------------|------------|
| `error-handling` | `reliability`, `qa` |  |
| `type-change`, `public-api` | `architect` |  |
| `integration-point` | `reliability` |  |
| `new-code-path` | `observability` |  |
| `dependency-change` | `security`, `devops` |  |
| `agent-behavior` | `agent-safety` |  |
| `decision-record` | `decision-rigor` |  |
| `comments-or-docstrings` | `code-quality` | `doc-accuracy` |
| `command-execution` | `security` |  |
| `untrusted-input` | `security` |  |
| `artifact-or-rollback` | `devops`, `security` |  |

The last three cover the issue rows "Auth, secrets, execution, or untrusted
input" and "CI, deployment, artifacts, or rollback". Their `auth`, `secrets`,
`CI`, and `deployment` halves are path-shaped and live in the risk table above;
the execution, untrusted-input, artifact, and rollback halves are not. Matching
those as path words was measured against the whole corpus above and produced no
true risk surface at all: `eval` matched 183 paths (an analysis corpus of
`eval-*` reports), `commands` 58, `artifact` and `artifacts` 63 (mostly an
eval-artifact report directory), `execution` 28 (ADR titles), `rollback` 1
(an operations runbook). Declaring them from the diff body keeps the routing
faithful to the issue without re-creating the over-fire the risk table's whole
path word matching exists to prevent.

## Why selection is not left to prompt prose

Process step 4 once told the reviewer to decide each axis from that axis
prompt's `When This Axis Applies` section. These canonical prompts have no such
section: `analyst`, `architect`, `qa`, `security`, `devops`, `roadmap`. For most
axes there was nothing to read and the routing was re-derived on each run. The selector is a pure function of its arguments, so the
same change selects the same axes every time, and the source repository's review
skill test suite asserts each rule above against the script's real output. Issue
#4981 records the reopening that motivated this.

## Coverage against CI

`/review` is a strict superset of CI only in deep-review mode, when it runs the full canonical set. Risk-selected `/review` can be narrower than CI, because it may skip axes that do not apply. The 4 local-only skill axes need local code execution and repo state, so CI cannot run them; they are language-agnostic, risk-selected or pinned like any axis, and tracked in a set of their own (step 4b).
