# Duplicate code detection

Python copy/paste duplication may not grow. A token-based detector
([jscpd](https://jscpd.dev), pinned in `package.json` and `package-lock.json`)
scans authored Python. Existing duplication is recorded in
`.jscpd-baseline.json`. The baseline can only shrink.

## Run it

```bash
uv run python scripts/validation/check_duplicate_code.py
uv run python scripts/validation/check_duplicate_code.py --base-ref origin/main
```

Run `npm ci --ignore-scripts` to install the integrity-locked detector.
Without that installation, the checker exits with a configuration error.
Pre-PR then reports the gate as `BLOCKED` with `reason=tool.absent`, not as a
duplicate-code failure. The push still stops, because nothing was measured.
The checker runs only the locked `node_modules/jscpd` runner and ignores the environment.

## What is scanned

`.jscpd.json` scans Python only, with `minTokens` 100 and `minLines` 10.
It ignores generated mirror trees, because each has a canonical source that
stays in scope: `src/{copilot-cli,codex,hermes,muse,cursor}`,
`src/claude/{lib,hooks}`, `src/claude/skills/review/scripts`, and `.claude/hooks`.
The `.claude/lib` package mirrors and linked bootstrap files are excluded.
Its hand-written dispatcher modules remain in scope.
Three bundled copies are also excluded: `metrics_writer.py` in the spec skill,
and `redact_secrets.py` in the spec and github skills.
Parity tests require each copy to match its source in `scripts/`.
The canonical scripts and neighboring authored skill scripts remain scanned.
See `.agents/governance/GENERATOR-FILES.md`.
Do not add hand-written paths to the ignore list. Record the debt instead.

## When it fails

| Message | Fix |
|---------|-----|
| new or occur more often than the baseline allows | Extract the shared code into one function or module. Never add a baseline entry. |
| baseline entries no longer occur | Run `check_duplicate_code.py --prune`, then commit the smaller baseline. |

Editing code inside an existing duplicated block changes its fingerprint, so
the old entry goes stale and the edited block reads as new. Consolidate the
block in the same change.

`--base-ref` caps the ceiling at the fork-point baseline, so a branch cannot
hand-edit the baseline to hide new duplication.

## Baseline versions

The gate reads and writes version 2 baselines, the format of jscpd 5.4.4.
Version 2 fingerprints hash only the code tokens of a clone, so they cannot be
compared with version 1 fingerprints.

When the fork point still holds a version 1 baseline, `--base-ref` does not
compare against that file. It checks out the fork-point tree in a temporary
clone and scans it with the locked runner and the fork point's `.jscpd.json`.
The result is the ceiling, so regenerating the baseline on a branch still cannot
hide a new clone. The gate stops with exit code 2 if that tree holds more clones
in total than the version 1 file allowed. That check compares totals, not single
clones. In the migration, 293 recorded clones became 292: three 10-line clones
that 5.4.3 missed came in, and four old entries have no separate new entry (two
of those were not traced). Any other version also exits 2.

jscpd 5.4.4 can still read a version 1 file, but the gate does not use that. On
an unchanged tree it marked 18 existing clones as new.

If your branch still has a version 1 `.jscpd-baseline.json`, merge `main` and
take its file, run `npm ci --ignore-scripts`, then run `--prune` if entries are
stale. jscpd 5.4.3 and older cannot read version 2, so a rollback must restore
the checker, both package files, and the version 1 baseline together. The
rollback PR's own `--base-ref` check then exits 2, because its fork point holds
version 2.

A later jscpd release can find other clones and keep version 2. The gate has no
automatic path for that: the bump fails until the new clones are removed or the
gate gets a reviewed migration.

The one-time migration ran on `main` plus the updated checker and package files:

```bash
npm ci --ignore-scripts
mv .jscpd-baseline.json /tmp/jscpd-baseline-v1.json
uv run python scripts/validation/check_duplicate_code.py --init
uv run python scripts/validation/check_duplicate_code.py --base-ref origin/main
```

The last command proves that the new file adds nothing to the fork point.

Exit codes follow ADR-035: 0 ok, 1 duplication grew or baseline stale,
2 config error, 3 jscpd or git failure.
