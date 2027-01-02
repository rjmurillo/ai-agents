## Architecture

- `_SEQUENCE`: a tuple of `_Gate(name, run, skip_when_quick, ci_owned_by, notes)` read by one loop, so adding a gate is one line. `--quick` skips `skip_when_quick` rows; `--ci-owner` runs the `ci_owned_by` rows of one CI job. No hook runs the sequence (ADR-135).
- `scripts/workflows/`: Actions step helpers.
