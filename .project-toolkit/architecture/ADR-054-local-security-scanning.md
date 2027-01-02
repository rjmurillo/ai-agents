---
id: ADR-054
status: accepted
date: 2027-01-01
decision-makers: [rjmurillo]
supersedes: []
superseded-by: null
explainer: null
implemented: true
---

# ADR-054: Local Security Scanning

**Status**: Accepted (amended 2026-05-02, 2026-09-29, 2026-12-20, 2026-12-23, 2027-01-01)
**Date**: 2026-02-19
**Revised**: 2027-01-01
**Deciders**: Security Agent, DevOps Agent
**Context**: Pre-push security scanning to complement CI-based CodeQL

---

## Amendment 2027-01-01: the Semgrep scan moves from pre-push to CI

Change: the `security-scan` job leaves the pre-push hook. The `semgrep-changed-files`
job in `.github/workflows/pytest.yml` runs the same scan with
`git_hook_policy.py semgrep-range`, on the files a change touches. `Run Python Tests`
needs that job, so a finding blocks the merge. A developer can run the same command on
demand.

Reason: the owner directed on 2027-01-01 that local hooks are fast feedback and that CI
is the gate (ADR-135, Amendment 2027-01-01). Semgrep never runs in a hook.

Budget: the scan stops itself at 480 seconds, inside the 600 second limit of the job, so
the log names the cause. One run over 26 files took 112 seconds on 2027-01-01. The 840
second budget stays for the on-demand `semgrep-push` command.

What this amendment does NOT change: the rules, the exclusions, the finding policy, and
the exit codes. Read each later statement that places the scan in pre-push as history.

---

## Amendment 2026-12-23: clear raw-SQL findings that hold constant SQL

The registry rule
`python.sqlalchemy.security.sqlalchemy-execute-raw-query.sqlalchemy-execute-raw-query`
reports at `ERROR` for `.execute()` calls whose SQL is built from parts. It
does not check for SQLAlchemy or for runtime input, so it blocked stdlib
`sqlite3` calls built only from module constants.

The gate clears a finding from this one rule when the pushed file's syntax tree
proves the SQL constant. Every `.execute()` call on the finding's lines must
build its first argument only from literals and from names that the file always
binds to constants, by assignment or by a loop over a constant. It can
join them with an f-string, `+`, `%`, `*`, `.format()`, `.join()`, or a
conditional expression. Any other shape keeps the finding blocking: a parameter,
another call, an attribute, a list, a shadowed name, a name with any unproved
binding, or an import of a function named `execute`. A later argument also
blocks when it builds text from runtime values with an f-string, `+`, `%`,
`.format()`, or `.join()`, unless the whole argument is a tuple, list, or dict
display of bound parameters. A source that is not UTF-8, has a lone carriage return, or
does not parse blocks too.

A file that has a star import, or that uses a listed dynamic binder such as
`locals`, `exec`, or `setattr`, clears literals only. The proof and the list are in
`scripts/validation/semgrep_constant_sql.py`. When a scan report passes, the
gate prints a `NOTE` with the reported path and line of each cleared finding. A
proof that stops on an error keeps the finding blocking and prints the path and
the error. Lefthook hides output from a passing push, so `CONTRIBUTING.md` names
the setting that shows the notes.

Issue #7876, opened by the repository owner, asks for an exclusion in the hook
policy. This proof replaces the exclusion it proposed.

This narrows the Threshold, so ADR-053 applies. The rationale it narrows, quoted
from this record: "security findings discovered in CI (CodeQL CWE-22 path
traversal) create significant overhead". The proof keeps that early feedback for
all SQL it cannot prove constant. The impact is under Limits, and the
alternatives are below.

A paired eval on 2026-12-24 scored the gate decision on 36 files with Semgrep
1.189.0 and `--config auto`. Thirteen hold constant SQL that the rule flags, 21
hold injection or unproved SQL, and two are clean controls. Fifteen cases were
added after the first candidate, so the set is not held out. Six of them come
from the second panel review.

| Gate | Correct |
|---|---:|
| Base `ae0544be06` (2026-12-23) | 23/36 |
| Rule excluded for files without a SQLAlchemy import, `d68cecd488` (2026-12-24) | 16/36 |
| Before the second panel review, `22f89010a8` (2026-12-23) | 32/36 |
| This amendment, `d68cecd488` (2026-12-24) | 36/36 |

Alternatives rejected:

- **Exclude the rule for files that do not import SQLAlchemy.** This unblocked
  all 20 injection and unproved cases in files without that import. The other
  matching registry rule, `formatted-sql-query`, reports at `WARNING`.
- **Apply the proof only to files that import `sqlite3`.** This also scored
  36/36. It would keep the false positive for constant SQL in a file without that
  import. In such files it would also block the later-argument clears below.
- **Allowlist an inline `nosemgrep` directive.** The scan disables native
  suppressions, and an annotation proves nothing about the SQL.
- **Document the literal-SQL pattern only.** Each false positive still costs a
  push attempt and a rewrite of safe code. The chosen proof costs one module of
  296 lines (`d68cecd488`, 2026-12-24), which can clear injection if it is wrong.
  The closed shape list and the block on every unknown shape limit that cost.

Limits:

- The proof reads one file and finds dynamic rebinding by name. It cannot see
  other code that sets this module's attribute, such as a mock or a library
  given this module. It also cannot see reflection that avoids the listed names,
  such as a binder reached through a string, a write to a closure cell, or a
  function rebuilt with other globals.
- The proof takes the first argument as the SQL. A wrapper that takes SQL as a
  later argument can clear when that argument does not build the text inline,
  such as a name, an attribute, an item, a call result, or a collection.
- Bound parameters joined inline with `+` also block, and so does a conditional
  or a comprehension that builds parameter text. Assign them to a name first.
- SQL from a function parameter stays blocked even when every caller passes a
  literal. The second push in issue #7876 has this shape and still blocks.
- Loops, unpacked names, `.join()`, `*`, and conditional expressions serve the
  issue's constant-SQL criterion. They come from eval cases or, for unpacked
  names and `*`, from unit tests. No blocked push needed them. Clear another shape only after a push blocks on constant SQL and a
  literal rewrite is not practical. That change amends this record and needs a
  new `adr-review`.
- The remote Semgrep check has its own policy and does not change.

To roll back, pass `lambda _finding: None` to `findings_are_nonblocking` in
`scripts/validation/semgrep_constant_sql.py`. Remove the unused `partial` import, and
`base_dir` from `report_is_nonblocking` and its callers. Every match then blocks.

Refs: issue #7876.

---

## Amendment 2026-12-20: evaluate blocking severity from scan results

In local fixture scans, Semgrep 1.171.0 and 1.189.0 both return `HIGH` and
`CRITICAL` findings without a filter. On both versions, `--severity ERROR`
drops those findings.
The pre-push hook scans without a severity filter. After verifying the scan
report, it clears Semgrep's finding exit only when all findings carry known
advisory severities. This keeps `ERROR`, `HIGH`, and `CRITICAL` blocking and
preserves a nonzero exit for unrecognized findings.

The paired eval checks `ERROR`, `HIGH`, `CRITICAL`, `WARNING`, `INFO`, and
a clean target. The sampled registry contained no `HIGH` or `CRITICAL` rules.
See the [claims ledger](../critique/ADR-054-claims-ledger.md) for the live scan.

Refs: issue #7723.

---

## Amendment 2026-09-29: the 900 second budget is a per-job kill ceiling

Change: the 900 second `security-scan` budget in Implementation Notes is the
per-job kill ceiling, the longest the job may run before Lefthook kills it. It
is not an expected duration. ADR-104 sets a separate 300 second target for the
whole pre-push hook. The two figures measure different things, so both stand. A
single job can exceed the 300 second target without reaching its ceiling.

Evidence: `.project-toolkit/metrics/gate-latency-v0.7.0.md` (PR #5813, one
4-CPU container, 2026-09-16, n=2 per pre-push class). `security-scan` took 9.96
seconds at worst. Whole pre-push hooks took 124 to 128 seconds.

What this amendment does NOT change: the 900 second and 840 second budgets, and
the scanner's rules.

Refs: issue #5318, item 5.

---

## Amendment 2026-05-02: CWE-22 scope narrowing for the `security-scan` skill

Scope of this amendment: the internal `security-scan` skill at `.claude/skills/security-scan/scripts/scan_vulnerabilities.py`. This is a SEPARATE tool from the Semgrep pre-push job described in the Decision and Implementation sections below. The skill is a regex-based scanner invoked manually or by Claude during code review; the Semgrep job runs through Lefthook. Both fall under the broader "local security scanning" umbrella.

Change: the skill no longer detects CWE-22 (path traversal). CWE-22 detection is delegated to CodeQL's `python-security-extended.qls` query suite, which runs on every PR via `.github/workflows/codeql-analysis.yml`. The skill remains in scope for CWE-78 (command injection).

Rationale: PR #1841 demonstrated that the regex CWE-22 patterns generated false positives on safe `Path(__file__)` derivations (seven inline suppression annotations were added across three files to silence them). A buy-vs-build analysis (issue #1843) confirmed CodeQL's taint-tracking dataflow is a strict superset of what the regex caught for CWE-22, and the regex's substring-on-variable-name heuristic missed real attacker-controlled paths anyway. Path-traversal detection is Context (table stakes), not a competitive differentiator; CodeQL is the right tool.

What this amendment does NOT change:

- The Semgrep pre-push policy is unchanged. Whatever CWE-22 patterns its `--config auto` ruleset matches continue to fire.
- ADR-054's core decision (run lightweight security scanning before push) is intact.
- The fast-feedback goal remains. Lefthook enforces a 15-minute hard limit.

Authoritative scope statement for the skill: see `.claude/skills/security-scan/SKILL.md` `## Scope`.

Refs: issue #1843, PR #1841, PR #1851, branch `agent/issue-1843`.

---

## Context and Problem Statement

PR #908 demonstrated that security findings discovered in CI (CodeQL CWE-22 path traversal) create significant overhead:

1. **Late feedback**: Findings appear after PR creation, not during development
2. **Review noise**: Security comments pollute PR threads
3. **Wasted cycles**: Reviewers spend time on issues that could be caught locally
4. **Slower iteration**: Developers must context-switch back to fix security issues

The local pre-push pipeline runs lint, type checks, tests, and governance validation. Before this decision, it lacked security scanning for code vulnerabilities.

ADR-041 established CodeQL integration with a multi-tier strategy. Tier 1 (CI/CD) provides enforcement. Tier 2 (local) and Tier 3 (automatic PostToolUse) are optional developer conveniences. Neither tier runs in the pre-push hook.

**Key Question**: Should all PRs with code changes run local security scans before push?

## Decision

Scan changed code files with Semgrep: in CI since 2027-01-01, in a Lefthook pre-push job
before.

**Tool choice**: The pinned Semgrep executable only. Bandit remains an
alternative considered, not a fallback.

**Rationale for tool selection**:
- **semgrep**: Cross-language support for Python, PowerShell, JavaScript,
  TypeScript, and YAML through one CLI
- **bandit**: Python-only but zero dependencies, well-established
- **CodeQL CLI**: Too slow for pre-push (30-60 seconds minimum), requires database build

**Scope**: Changed files only (consistent with existing pre-push patterns).

**Threshold**: Semgrep `ERROR`, `HIGH`, and `CRITICAL` findings block the push.
Known lower severities are advisory. The
[2026-12-23 amendment](#amendment-2026-12-23-clear-raw-sql-findings-that-hold-constant-sql)
clears one raw-SQL rule when the source proves its SQL constant.

**Local bypasses**: Git `--no-verify`, Lefthook disable and configuration
override mechanisms, and direct hook edits technically exist. Repository policy
forbids using them to skip required checks. A disputed finding requires a code
fix or security-owner decision. Protected CI remains the authoritative remote
backstop.

### Implementation

Until 2027-01-01 the `security-scan` job in `lefthook.yml` invoked
`scripts/validation/git_hook_policy.py semgrep-push`. For each pushed ref
update, the policy computes changed paths from its resolved push range. It uses
the `origin/main` merge base when available, with existing-remote or `main`
fallbacks. It materializes each pushed tree and scans supported files from that
tree, not from the working tree.

The script:

1. Resolves each pushed ref update and its changed paths
2. Filters to supported extensions: `.py`, `.ps1`, `.psm1`, `.js`, `.ts`, `.yaml`, `.yml`
3. Runs `semgrep scan --config auto --error --json` on matched files
4. Verifies target coverage and scanner errors, then checks finding severities
   and proved constant SQL to decide whether to block
5. Rejects inline Semgrep suppressions

### Installation

The pinned development environment provides Semgrep. See
[CONTRIBUTING.md](../../CONTRIBUTING.md#security-scanning).

## Rationale

### Alternatives Considered

| Alternative | Pros | Cons | Why Not Chosen |
|-------------|------|------|----------------|
| Status quo (CI-only) | No local setup | PR #908 proves late feedback is costly | Delays feedback loop |
| CodeQL CLI in pre-push | Comprehensive coverage | 30-60s minimum, requires database | Too slow for pre-push |
| bandit only | Zero dependencies | Python-only, misses PowerShell | Incomplete coverage |
| semgrep + bandit | Defense in depth | Redundant for Python, slower | Diminishing returns |
| IDE-only (extensions) | No hook friction | Not enforced, inconsistent | Optional = often skipped |

### Trade-offs

**Changed Scope vs. Coverage**: Semgrep scans changed pushed files. CI retains
repository-level CodeQL scanning for defense in depth.

**Pinned Tool vs. Optional Tool**: Semgrep is required through the frozen uv
environment. A missing executable is an environment failure, not a silent skip.

**Changed Files vs. Full Repo**: Scanning only changed files trades completeness for speed. New vulnerabilities in unchanged code remain CI's responsibility.

## Consequences

### Positive

1. **Shift-left security**: Catch blocking Semgrep findings before push
2. **Cleaner PRs**: Security findings fixed before PR creation
3. **Faster iteration**: Local feedback loop
4. **Developer education**: Immediate exposure to secure coding patterns
5. **Reduced review noise**: Fewer security comments in PR threads

### Negative

1. **Tool restoration**: Requires the pinned uv development environment
   - **Mitigation**: One `uv sync --frozen --extra dev` restores all hook tools
2. **False positives**: May flag safe patterns
   - **Mitigation**: Rewrite the code or obtain a security-owner policy change
3. **Push friction**: Adds local scanning work before each applicable push
   - **Mitigation**: Scans only changed files from the pushed trees

### Neutral

1. **CI redundancy**: CodeQL continues running in CI
   - **Rationale**: Defense in depth, different rule sets
2. **Local bypass mechanisms**: `--no-verify`, Lefthook overrides, and direct
   hook edits remain technically available
   - **Policy**: Do not use them to skip required checks; protected CI remains
     the authoritative remote backstop

## Implementation Notes

### Performance Budget

| Boundary | Enforced budget |
|----------|----------------:|
| On-demand `semgrep-push` scan deadline | 840 seconds |
| CI `semgrep-range` scan deadline | 480 seconds |
| CI `semgrep-changed-files` job limit | 600 seconds |

### Exit Code Handling

Per ADR-035:
- Exit 0: Successful scan with no blocking findings
- Exit 1: Blocking or unrecognized findings
- Exit 2: Configuration or scan report error (blocking)
- Exit 3: External tool error (blocking)

### Integration with ADR-041

This ADR complements ADR-041's multi-tier strategy:

| Tier | Tool | Trigger | Coverage |
|------|------|---------|----------|
| 1 (CI) | CodeQL | PR push | Repository-level |
| 2 (Local) | CodeQL CLI | Developer-initiated | Developer-selected |
| 3 (Auto) | CodeQL | PostToolUse hook | Quick queries |
| **4 (Pre-push)** | **Semgrep** | **git push** | **Changed pushed files** |

### Suppression Policy

Inline Semgrep suppressions are rejected. A disputed finding requires a code
fix or security-owner policy decision, not a justification-based bypass. The
2026-12-23 amendment is such a policy decision, reviewed in
[debate log 3](../critique/ADR-054-debate-log-3.md). It clears by proof and reads
no annotation.

## Related Decisions

- [ADR-086: Lefthook for Local Git Hook Orchestration](./ADR-086-lefthook-local-hook-orchestration.md)
- [ADR-041: CodeQL Integration](./ADR-041-codeql-integration.md)
- [ADR-035: Exit Code Standardization](./ADR-035-exit-code-standardization.md)

## References

- [semgrep documentation](https://semgrep.dev/docs/)
- [OWASP Top 10](https://owasp.org/www-project-top-ten/)
- [CWE Top 25](https://cwe.mitre.org/top25/)
- `.project-toolkit/retrospective/2026-01-15-pr-908-comprehensive-retrospective.md`
- Issue #949

---

**Supersedes**: None (extends ADR-041)
**Amended by**:
[2026-12-23](#amendment-2026-12-23-clear-raw-sql-findings-that-hold-constant-sql),
[2026-12-20](#amendment-2026-12-20-evaluate-blocking-severity-from-scan-results),
[2026-09-29](#amendment-2026-09-29-the-900-second-budget-is-a-per-job-kill-ceiling),
[2026-05-02](#amendment-2026-05-02-cwe-22-scope-narrowing-for-the-security-scan-skill)
