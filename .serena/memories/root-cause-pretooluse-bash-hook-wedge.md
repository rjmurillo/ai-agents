# PreToolUse Bash Hook Wedge: July 2026 Copilot CLI Incident

**Pattern ID**: RootCause-Hooks-001
**Category**: Hook failure and host timeout behavior
**Created**: 2026-07-08
**Source**: [July 7 incident report](https://github.com/rjmurillo/ai-agents/issues/2947)

## Later probe: Copilot CLI 1.0.72-1

In the July 2026 probe, Copilot CLI 1.0.72-1 failed open. The tool ran after the host's
PreToolUse hook timeout. The recorded trials covered 2 and 5 seconds. Timeouts of
35 seconds or longer remained unmeasured.

[Probe summary](../../src/claude/skills/agent-harness-reference/references/probe-evidence.md#4-copilot-cli-1072-1-contract-correction) ·
[E096 decision record](decisions/decision-a-copilot-hook-timeout-fails-open-so-no-dispatch-budget-can-rely-on-the-host.md).

## Earlier observation: 2026-07-07

The session denied every Bash command. The Copilot CLI version was not recorded.

```
Denied by preToolUse hook from "repo settings" (hook errored)
```

Copilot read the hooks from `.claude/settings.json`. The wedge started during a large batch
with many concurrent sessions, degraded Git state, and a large memory corpus.

### Timeout hypothesis

The incident team suspected that the host killed an advisory hook after a slow Git lookup
or memory scan and then reported the failure as a denial. `_remote_repo_name` allowed
5 seconds for its Git subprocess. Topical memory injection had a 2-second host budget,
and the correction applier had a 3-second budget and scanned over 800 memory files.
Both bounds supported the timeout hypothesis. The team could not confirm the exact hook
failure from the wedged session.

## Hook budget lesson

The hardening shortened the Git lookup timeout and budgeted the correction scan from hook
entry to give the hook time to return its own result.

Corollary: bounding a scan with a deadline anchored at *scan start* is insufficient when a
subprocess (git) runs *before* the scan under the same host budget. Anchor the deadline at the
hook's entry (`main()` start) and pass it through, so a slow subprocess shrinks the scan window
instead of pushing total wall-clock past the host timeout.

## Historical hardening in PR #2948

- `scripts/hook_utilities/guards.py` (+ synced copies `.claude/lib/...`,
  `src/copilot-cli/lib/...`): `_remote_repo_name` git subprocess `timeout=5` -> `timeout=1`, so
  the per-tool-call git lookup stays under the 2s tightest host timeout (topical-memory-injection
  in `.claude/settings.json`). Failure still degrades to
  None -> identity "unknown" -> pyproject `[project].name` corroboration keeps project identity
  correct. No generator run needed (straight lib sync; all three copies edited identically).
- `.claude/hooks/PreToolUse/invoke_correction_applier.py` (+ generated Copilot mirror
  `src/copilot-cli/hooks/PreToolUse/invoke_correction_applier__Bash_f620ca.py`, regenerated via
  `build/scripts/generate_hooks.py`): bounded the `.serena/memories` scan
  (`_MAX_FILES_SCANNED`, `_MAX_TOTAL_BYTES`, wall-clock deadline) AND anchored a
  `_HOOK_WALL_BUDGET_SECONDS = 2.5` deadline at `main()` entry, passed into `scan_memories`, so
  git-time + scan-time together stay under the correction-applier host timeout (3s). The directory
  walk itself is now bounded during lazy `rglob` iteration (see `_collect_memory_files`): the prior
  `sorted(rglob(...))` materialized and ordered the entire tree before any cap applied, which on an
  800+ file corpus could blow the host timeout this hook exists to prevent. `scan_memories` also
  clamps a caller-supplied hook-wide deadline to its own `_SCAN_DEADLINE_SECONDS` budget.
- `tests/test_hook_plugin_guards.py::test_origin_lookup_timeout_under_host_budget`: regression
  guard. Reads `.claude/settings.json`, takes the minimum explicit PreToolUse hook timeout, and
  asserts the git lookup timeout is strictly less than it. Catches both a future git-timeout
  increase and a host-timeout decrease. Mirrors the #2811 `call_args.kwargs["timeout"]` pattern.

## Recovery

Two on-disk edits left the running session wedged. Restarting Copilot CLI reloaded
`.claude/settings.json` and cleared the wedge in that session.

## Post-restart diagnostic (pinpoint in seconds once bash works)

Feed a benign payload to each configured Bash-matcher hook and check exit code + duration:

```
echo '{"tool_name":"Bash","tool_input":{"command":"echo diagnostic"}}' \
  | timeout 10 python3 .claude/hooks/PreToolUse/<hook>.py ; echo "exit=$?"
```

An unexpected non-zero exit or local timeout identifies a hook to investigate.

## Detection Signals

- Every bash command denied with "(hook errored)" from "repo settings".
- Harness reports "Not a git repository" or `.git` is degraded/bloated.
- `.serena/memories/` has grown large (hundreds/thousands of files).
- Onset immediately after a large multi-session agentic batch.

## Related

- Timeout-hardening convention: `tests/test_timeout_hardening_2811.py`,
  `tests/test_security_gate_timeouts_2810.py` (issues #2810/#2811): subprocess calls must pass a
  timeout and degrade `TimeoutExpired` to a handled result). This wedge is the next layer:
  the subprocess timeout must also be *smaller than the host hook timeout*.
- Static hook contract validator: `scripts/validation/hook_contracts.py` validates settings.json
  timeout range (1-300) and exit-code docs, but does NOT yet cross-check internal subprocess
  timeouts against host timeouts. Candidate future gate.
- Consumer-repo identity guard rationale: issue #2610 (git-origin authoritative, not `.agents/`).
