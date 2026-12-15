# v0.7.0 fail-closed verification: review calibration

Part of the v0.7.0 fail-closed verification report, `../failclosed-verification-v0.7.0.md`. This part holds the method and the results of the `/review` calibration.
Paths that start with `failclosed-verification-v0.7.0/` or `review-calibration-v0.7.0/` are relative to `.project-toolkit/metrics/`. A bare file name names a sibling part of this report or a source file elsewhere in the repository.

Ten merged changes from this repository, five low-risk and five high-risk,
went through `/review`. The labels, with the source commit and the required
axes per change, are in `review-calibration-v0.7.0/labels.json`. Commit
`d259ba8413` (2026-12-15) froze them before the scored runs. Per-run records
are in `review-calibration-v0.7.0/records.json`.

Order of events (`OBSERVED`): the freeze commit has the committer time
02:43:12Z. The first scored run started at 02:50:22Z and the last one ended at
02:53:39Z, from the birth time and the last write time of each run's stream
file. The last write time less the recorded run time gives about 02:50:20Z
for that first start. Both times are after the freeze. Two pilot runs at 02:45Z and 02:47Z used commit `6ddc535617` (2026-11-25),
which is not in the sample. The frozen `labels.json` has the SHA-256 digest
`53c3821bdd2a8cc335d64d2a2bacfd6caf9050eb585b0df9cdd47c14e67e312f`, and no
later commit on the branch changes the file.

Selection (`OBSERVED`): I picked the 10 changes by hand from a list of 88 commits on `main` dated 2026-11-23 to 2026-12-13,
and I set each risk class myself. There was no
random draw, so the sample can carry my selection bias.

Method: each change was reverted and applied again in its own local clone of
`e5aa2497f9` (2026-12-14), so the diff is the historical one and the review
skill is the current one. One model for all runs: `claude-sonnet-5-5`, on
Claude Code 2.1.346, headless, with the prompt `/review`. The forge was a
stub. Five runs ran at the same time.

| Risk class | Runs | Median wall time | Range | Runs that started axis subagents | Required axis slots | Missed slots |
|---|---|---|---|---|---|---|
| Low | 5 | 52.5 s | 22.5 to 198.7 s | 3 | 18 | 10 |
| High | 5 | 36.8 s | 28.6 to 129.5 s | 1 | 30 | 25 |

The class medians do not show the path each run took. 4 of the 5 high-risk
runs did not run the axis pipeline, and those runs were the short ones. With
one run per change, this is an association, not a measured cause. Time and
misses by path:

| Path | Runs | Median wall time | Required axis slots | Missed slots |
|---|---|---|---|---|
| Delegated (started axis subagents) | 4 (L1, L3, L5, H5) | 105.1 s | 18 | 5 |
| In-session (no subagent) | 6 (L2, L4, H1, H2, H3, H4) | 32.1 s | 30 | 30 |

The 35 missed slots, by cause:

| Cause | Slots | Runs |
|---|---|---|
| The run reviewed the diff in its own session and ran no axis | 30 | L2, L4, H1, H2, H3, H4 |
| `spec-compliance` ran and returned `UNKNOWN`: no spec was reachable | 3 | L3, L5, H5 |
| The label requires the axis and the run did not select it (`devops`, `security`) | 2 | H5 |

Facts that bound these numbers (`OBSERVED`):

- No run wrote a marker. `validate_review_marker.py --ref HEAD` exits 1 on all
  10 clones after the run. A change that missed an axis could not pass `/ship`.
- Each in-session run said that it did not run the full review and that it
  wrote no marker. Stated verdicts on that path: `UNKNOWN` twice, `WARN` once,
  `PASS` once (H3, labeled "single-pass direct review, no marker written"),
  and none twice.
- No delegated run reached a marker: 3 ended `WARN` and 1 ended `UNKNOWN`.
  Two of them said the stubbed forge left the context `partial`, which bars a
  `PASS` from an axis.
- In 4 runs the first call to `select_axes.py` used a path without `scripts/`
  and failed. Three runs found the script on the next call. H1 did not, and it
  reviewed in-session.
- L3 shows five axis rows, four `PASS` and one `UNKNOWN`, and made one
  subagent call for all of them. The
  missed-slot count uses the frozen definition, which reads rows.
- The selector alone, given only the changed paths, omits `reliability` and
  `security` for H3 and `devops`, `reliability`, and `security` for H5. The
  labels came from reading each diff, so a label can ask for more than the
  path rules select.

Limits: one model that is not the owner's default, one run per change, no
forge, project settings only, and five runs at a time. The cause of the
in-session path is not measured. The sample does not show whether `/review`
passes a valid low-risk change to a marker when a forge and a spec are
present. The runs that did reach a marker are 10 of the 19 missing-report
`/ship` runs in `live-ship-runs.md`, all on fixture L3, and they are not part of the scored
sample.
