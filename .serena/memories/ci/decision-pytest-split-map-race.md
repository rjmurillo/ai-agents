# Decision: one durations map per run, because green did not mean every test ran

## Question

Issue #7835 asked for a Renovate rule so the plugin scanner lock and the scanner
action stop merging apart. Why could the lock merge alone at all, when
`test_scanner_project_lock_pins_the_action_wheel` fails on it?

## Conventional answer

Group the two updates, or turn off automerge for the lock. The issue offered
only these. The split plugin's docstring said each test file lands on exactly one
leg whatever the durations map holds.

## First-principles position

The required check was green on a tree that fails the test, so the test did not
run. The docstring's promise needs every leg to read the same map. Each leg
restored the newest cached map by prefix, and legs start minutes apart, so a push
to main that saved a new map in between split the legs over two maps.

## Evidence

- PR #8160 (lock only, merged 2026-12-17) ran legs 3, 4, 5 on map `dbeaa6dce872`
  and legs 1, 2, 6 on `6b2f0f9898d4`. Rebuilding both maps from the run
  artifacts gives the same digests. With that assignment 726 of 2872 modules land
  on no leg, the pin test among them. With one map the count is 0.
- PR #7734 (lock only, merged 2026-11-27) also ran on two maps, and no leg log
  names the pin test.
- 9 of 47 successful pull request runs from 2026-12-23 to 2026-12-24 (UTC) had
  legs restore on both sides of a new save. Method: each leg's restore step
  start time against the cache list's creation times. Replayed with the new
  lookup, 0 of the same 47 differ.
- Not checked: whether the 2026-11-12 red main (#7331) had the same cause.

## Outcome

`scripts/ci/split_durations_map.py resolve` picks the newest map saved before the
run was created, so legs and reruns agree without a `needs:` on the matrix
(ADR-101 requirement 1). `check` in the coverage job fails the required check when
the legs' digests differ. A rerun of one leg after GitHub evicted the map, or
after 100 newer maps, also fails `check`; rerun all jobs then. The Renovate group ships too, because the lock and the
action still have to move together.

Rejected: a job that picks one map for the matrix (needs `needs:` on `test`), and
the check alone (it would have failed those 9 of 47 runs). Equal digests are
enough, because the split is a pure function of the map and the file path.

Cost: the `test` job token gains `actions: read`, and a GitHub API failure now
fails a leg. A map still uploading when the run is created can differ between
legs; `check` catches it. To undo, revert the resolve step, the permission, and
the check together.

Before you trust a green split run from before this change, compare the
`durations_sha256` values in its leg logs.
