# Review reference notes

Detail the `/review` body points to. Load it for the purpose and exit codes of the review scripts, or for the scope of a golden-principles result. No gate step, verdict rule, or stop rule lives here.

## Scripts

| Script | Purpose | Exit codes |
|--------|---------|------------|
| `validate_review_marker.py` (the `scripts` directory of this skill) | Validates the SHA-bound `Reviewed-By: /review@...` marker `/ship` requires and the review report its `Review-Artifact` digest covers. `--digest REPORT_FILE` prints that digest. | `0` valid, `1` missing, stale, bad axis list, or no valid review report, `2` config error |
| `citation_preflight.py` (same directory) | Finds citations the diff made stale, with the base branch's own checker. | `0` clean or no checker on the base, `1` stale citations, `2` not run |
| `review_depth_tier.py` (same directory) | Review depth tier from the diff on stdin, as JSON. | `0` emitted, `2` no diff header |
| `detect_infrastructure.py` (same directory) | Lists security-critical changed files. | `0` detection finished, `1` blocked under `--require-security-review`, `3` git unreadable under that flag |
| `taste_lints.py`, `scan_principles.py`, `scan_principles_core.py` (same directory) | Local axes 4 and 3. Procedures: `resources/{taste-lints,golden-principles}.md`. | see them |
| `select_axes.py` (same directory) | Selects the Stage-2 canonical axes and the local-only skill axes from verified changed paths and diff effects. Emits the selection, per-axis reasons, and skips as JSON. | `0` selection emitted, `2` config error (unknown pinned axis, or references directory missing or empty) |

## Local axis 3 scope (golden principles)

Scope: toolkit-artifact governance for GP-001, GP-003, GP-004, GP-005, GP-006 (script language, skill frontmatter, agent definitions, YAML logic, pinned Actions); GP-002 is hooks and review practice, GP-007 and GP-008 are taste-lints.
