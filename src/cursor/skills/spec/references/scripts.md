# Bundled scripts

Three helpers ship inside this skill so an installed plugin can run the gates
without a toolkit checkout. Resolve them from this skill's own directory, not
from a repository path.

All three live in this skill's own script folder, named here without a
leading path so nobody reads them as the upstream tree they were copied from.

| Script | Purpose | Exit codes |
|--------|---------|------------|
| `redact_secrets.py` | Redacts secrets from Step 0 and Step 0.5 tally text before any durable write. BLOCKING: a failure means do not write. | 0 success (redactions may have been applied), 2 usage or read error; `--help` for usage |
| `metrics_writer.py` | The single safe append point for the metrics tally files. Refuses a symlinked target (CWE-59) and opens with `O_NOFOLLOW` where the platform supports it. Takes `--path PATH` plus the line as `--line=LINE` or `--stdin`, never as a positional argument, so a line such as `-h` is data and not a flag. | 0 appended, 1 refused (symlink, path outside the working directory, I/O error), 2 usage error; `--help` for usage |
| `validate_spec_frontmatter.py` | Validates the frontmatter of generated REQ, DESIGN, and TASK files before Step 6 reports completion. | `0` valid, `1` validation failure, `2` configuration or file-read error |

`spec-entity-aliases.json` ships in this skill's `data/` directory beside them:
the alias table Step 0.5 uses to normalize topic names. `redact_secrets.py`, `metrics_writer.py`, and the alias
table are byte-identical copies of their canonical sources, pinned by `tests/skills/test_spec_bundle_parity.py`, so a toolkit run
and an installed-plugin run cannot disagree.
