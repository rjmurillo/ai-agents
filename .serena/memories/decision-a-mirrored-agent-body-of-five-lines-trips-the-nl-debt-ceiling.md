# A Mirrored Agent Body Of Five Kept Lines Trips The NL Debt Ceiling

**Atomicity**: 90%
**Category**: Gate design, correction of an earlier claim
**Source**: 2026-12-11 and 2026-12-13 sessions on an unmerged branch,
`feat/failure-analysis-agent`, fork `222b0d592e` (2026-12-11). Subject:
`scripts/validation/check_nl_structural_debt.py` and
`scripts/validation/nl_debt_ceiling.py`.

## The observation

A new agent under `templates/agents/` keeps its body in two authored files: the
partial and `<stem>.shared.md`. The NL structural debt ratchet fails the branch
when the body gives the detector 5 or more kept lines. A body with 4 or fewer
kept lines passes.

## Correction

A first draft of this record (2026-12-11, never merged) and issue #8117 said
that a new templated agent cannot pass the ratchet on its own branch. That is
wrong. PR #8129 (head `a36c3cca76`, 2026-12-12) adds a `failure-analyst` agent
with the same two-file layout. Its CI passed, and it merged as `b8c85d9564`
(2026-12-13).

Measured 2026-12-13 with `duplicate_blocks` on the partial and `shared.md`:

```text
a36c3cca76 body: _body_lines keeps 4 lines,  duplicate_blocks -> {}
unmerged body:   _body_lines keeps 43 lines, duplicate_blocks -> {'p|s': 39}
```

Surprise: the gate is a line-count threshold, not a block on new agents. 4 kept
lines pass, 43 fail with 39 windows.

## Why

1. `_body_lines` drops headings, fenced lines, rules, and lines shorter than
   `MIN_LINE_CHARS` (20).
2. `duplicate_blocks` counts only windows of `MIN_BLOCK_LINES` (5) kept lines
   with at least `MIN_BLOCK_CHARS` (200). Fewer than 5 kept lines form no
   window.
3. #8129 writes each section as one long paragraph line, so 4 lines survive.
4. When a window does form, `tighten()` in `nl_debt_ceiling.py` keeps a key
   only when the baseline at the fork point holds it, so a new pair gets
   allowance 0 and `--update-baseline` on the branch cannot raise it.
5. `build/generate_agents.py:397` reads the VS Code body from `shared.md` with
   no partial expansion, which is why the body has two authored copies.

All 19 agents that existed at `222b0d592e` (2026-12-11) carry a baseline pin
for their own pair, for example `silent-failure-hunter` with 89 windows.

## Options for a longer body

1. A maintainer adds the new pair to the baseline on `main`, with the reason.
2. `generate_agents.py` expands partials in `shared.md`, so the body has one
   authored owner (ADR-109 territory).
3. Keep the body to 4 or fewer kept lines, as #8129 does.

Tracking issue: #8117.
