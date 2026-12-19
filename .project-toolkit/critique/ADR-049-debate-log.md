# ADR-049 debate log for 2026-12-17

## Summary

- Record reviewed in place, [ADR-049](../architecture/ADR-049-pre-pr-validation-gates.md).
- Prior debate log. No prior debate log found for this record.
- Outcome. Consensus, 6 of 6 Accept in two rounds.
- Final status. Accepted. The review covers the amendment for #7587 and #7588.

## PR publication checks

The original plan called for automatic validation through `push-pr`. D20 Option B moves publication to `ship` after PR #8151 settles. The alternative of keeping both entry points leaves two ways to publish. D23 Option A changes the descriptions so publication requests select the reviewed path. The change remains reversible from `680237fcaa`.

## Round 1

The panel found no blocking change to the publication gate. The driver cannot commit a dirty tree. The install notice states this prerequisite. The two controls remain distinct. A successful first call alone establishes no execution result.

## Round 2

The architect and analyst checked the clarified report. Both confirmed that the caller commits before the driver publishes. The other four votes stand. The review covers local preparation only.

## Final reviewer positions

| Reviewer | Vote | Evidence or limit |
|---|---|---|
| architect | Accept | Item 3 preserves separate owners for repository checks and driver preflight. |
| critic | Accept | The publication decision still depends on #8151. |
| independent-thinker | Accept | The driver requires a clean tree. The caller must commit first. |
| security | Accept | Review proof and metadata checks remain in the publication path. |
| analyst | Accept | The pre-push job runs `pre_pr.py --compact` in `lefthook.yml`. |
| high-level-advisor | Accept | The record has no review date. The amendment changes no review schedule. |
