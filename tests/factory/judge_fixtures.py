"""Issue bodies the friction judge filed, trimmed from live issues. Record ids are shortened."""

from __future__ import annotations

FOOTER = (
    "Filed by the friction judge (`scripts/friction_judge`). The judge dedupes on the\n"
    "`friction-key` marker above. Close this issue when the cause is fixed; a later\n"
    "cycle files a new issue if the friction comes back."
)
WINDOW = "(2026-12-15T02:55:13Z to 2026-12-15T04:20:39Z)"

# Issue 8188: failed_tool_calls, a sessions count above the threshold.
TOOL_FAILURE = f"""<!-- friction-key: transcripts:tool-failure:655673dc24c4 -->
Friction class: `agent-tool`. Source: `transcripts`.
Scan window: 2026-12-11T02:42:04Z to 2026-12-18T02:42:04Z.

## Measured cost

- 11 failed_tool_calls {WINDOW}

## Evidence

- denials: 0 {WINDOW}
- failed_tool_calls: 11 {WINDOW}
- sessions: 11 {WINDOW}
- t3_threads: 0 {WINDOW}
- Record ids: `2d557bd4`, `492bcdbd`, `6393bb1c`

## Suspected root cause

The normalized failure `bash|stop: check-failed reviewed` recurs in 11 sessions.
Each new run pays for the same failure again.

{FOOTER}

## Step 0

### Q3

Factory agent runs that pay this agent-tool friction on every recurrence
"""

# Issue 8184: excess_tokens and tokens on one issue, so tokens must not count twice.
SPEND_ANOMALY = f"""<!-- friction-key: hub:spend-anomaly:claude-cli -->
Friction class: `model-provider`. Source: `hub`.
Scan window: 2026-12-11T02:42:04Z to 2026-12-18T02:42:04Z.

## Measured cost

- 5275108528 excess_tokens (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- 5275108528 tokens (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)

## Evidence

- median_session_tokens: 21988 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- requests: 34370 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- sessions: 14 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- tokens: 5275416360 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- Record ids: `a41b3334`, `33f346a7`

## Suspected root cause

14 sessions passed the spend floor of 100000000 tokens. Token-spend outliers usually
mean long waits, polling loops, or context that grows without compaction.

{FOOTER}
"""

# Issue 8195: no sessions or failed_runs key, so scored_sessions gives the count.
SCORER = (
    """<!-- friction-key: scorer:factory-efficiency:skill-rewrite-paid-baseline -->
Friction class: `agent-prior-run`. Source: `scorer:factory-efficiency`.
Scan window: 2026-12-11T02:42:04Z to 2026-12-18T02:42:04Z.

## Measured cost

- 5 iteration_cycles_events (2026-12-15T02:49:47Z to 2026-12-16T02:25:38Z)

## Evidence

- scored_sessions: 1 (2026-12-15T02:49:47Z to 2026-12-16T02:25:38Z)
- session_tokens: 203633954 (2026-12-15T02:49:47Z to 2026-12-16T02:25:38Z)
- waste_events: 5 (2026-12-15T02:49:47Z to 2026-12-16T02:25:38Z)
- Record ids: `95561eb1`

## Scorer verdict

- label: mostly_inefficient
- score: 0.4

## Suspected root cause

Run a cheap static and proxy preflight before launching paid baseline runners.

"""
    + FOOTER
)

# Issue 8186: runner minutes, and a failed_runs key with no sessions key.
RED_WORKFLOW = (
    """<!-- friction-key: actions:red:github-workflows-check-ruleset-drift-yml -->
Friction class: `agent-tool`. Source: `actions`.
Scan window: 2026-12-11T02:42:04Z to 2026-12-18T02:42:04Z.

## Measured cost

- 2 runner_minutes_on_failed_runs (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)

## Evidence

- completed_runs: 7 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
- failed_runs: 7 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
- failure_rate: 1 (2026-12-11T06:24:44Z to 2026-12-17T06:18:11Z)
- Record ids: `49990787630`, `49733611037`

## Suspected root cause

Workflow `.github/workflows/check-ruleset-drift.yml` failed 7 times on the default branch.

"""
    + FOOTER
)

# The spend finding after the judge switched to fresh tokens.
FRESH_SPEND = f"""<!-- friction-key: hub:spend-anomaly:claude-cli -->
Friction class: `model-provider`. Source: `hub`.
Scan window: 2026-12-11T02:42:04Z to 2026-12-18T02:42:04Z.

## Measured cost

- 4200000000 excess_fresh_tokens (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- 4300000000 fresh_tokens (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)

## Evidence

- fresh_tokens: 4300000000 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- median_session_fresh_tokens: 21988 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- requests: 34370 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- sessions: 14 (2026-12-11T04:07:39Z to 2026-12-18T00:14:23Z)
- Record ids: `a41b3334`, `33f346a7`

## Suspected root cause

14 sessions passed the fresh-token spend floor. Outliers usually mean long waits or
context that grows without compaction.

{FOOTER}
"""
