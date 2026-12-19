"""Friction judge: scan factory records for friction and file it as issues.

The judge runs as one cycle at a time. A scheduled runner (phase 1: a T3 Code
scheduled task) calls the subcommands in order:

1. ``scan`` reads the run records (hub telemetry, GitHub Actions, agent
   session transcripts), writes deterministic findings, and picks the
   sessions the scorer rubrics judge.
2. The runner gives each sampled session to a scorer agent with its rubric
   file. ``ingest`` turns verdicts below the passing score into findings.
3. ``file`` dedupes the findings against open issues and files the new ones
   with the ``friction`` label.
4. ``record`` appends the cycle to the ledger issue and returns the cadence
   decision: continue, lower the cadence, or abort.

All judge state lives in this repository (configuration and rubrics) or in
GitHub issues (findings and the ledger). No cycle reads state from the host
that runs it, so the loop can move to another host without a redesign.
"""
