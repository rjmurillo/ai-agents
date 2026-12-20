# ADR-054 severity amendment debate log

## Summary

**Outcome**: Consensus, six Accept votes in round 1. The ADR remains accepted.

**Claims ledger**: [ADR-054 claims ledger](ADR-054-claims-ledger.md).

## Change under review

[ADR-054](../architecture/ADR-054-local-security-scanning.md) amends the
pre-push scan threshold for [issue #7723](https://github.com/rjmurillo/ai-agents/issues/7723).
The panel reviewed the command, JSON verification, finding exit, tests, and
paired eval. The existing [decision memory](../../.serena/memories/decisions/decision-semgrep-severity-error-filter-drops-high-and-critical-rules.md)
recorded the original 1.171.0 reproduction. The refuting analyst verified the
ledger and corrected the contributor guide to name the report checks explicitly.

## Round 1

| Agent | Vote | Evidence and findings |
|---|---|---|
| Architect | Accept | Verified the hook validates target coverage and scan errors first. Requested recording the native selector's limit and the cost of scanning advisory rules. |
| Critic | Accept | Verified 4/6 on both base runs and 6/6 on the candidate. The raw unfiltered exit overblocked. A Python-owned exit tied the candidate. Requested naming the fixture rules in the ADR. |
| Independent thinker | Accept | Confirmed that a synthetic HIGH finding still blocked with explicit monitor metadata on both engine paths in pinned Semgrep. Requested a committed-SHA eval receipt. |
| Security | Accept | Verified that infrastructure exits stay blocking and that only a nonempty advisory-only result can clear a finding exit. Flagged exposure to errors from the larger set of rules. |
| Analyst | Accept | Verified the pin, compared the eval variants, and checked the target- and error-manifest paths. Requested a final eval bound to the committed candidate. |
| High-level advisor | Accept | Verified the policy's scope, scanner behavior, and test results. Recommended documenting the limits of the registry evidence and scanning-cost trade-off. |

## Decisions and resolutions

- Keep `--error` and clear its finding exit only for known advisory findings
  after verification. The pinned CLI rejects `CRITICAL` as a selector. The
  raw unfiltered exit scored 4/6. A fully Python-owned exit scored 6/6.
  Keeping `--error` makes a finding exit the default and limits Python to
  clearing it for a verified advisory-only report.
- Name the local fixtures in the ADR. The live registry snapshot and smoke
  scan measure the rules available at the time and the files scanned. They
  leave the registry-wide miss rate and scan-time impact undetermined.
- Bind the final eval to the reviewed commit in the pull request. Run the
  regression again when the pinned scanner changes.

No P0 or P1 findings. Roll back by reverting the code, tests, and documentation
together if the broader scan proves operationally unacceptable.
