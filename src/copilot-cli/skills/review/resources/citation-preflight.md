# Citation preflight (step 1a)

A diff that moves lines breaks each `path:line` citation that points into the moved file,
on lines the diff never touched. A fix made after the review makes the marker stale, so
the whole review runs again. This step finds those citations first.

## Command

```bash
( for d in "${CLAUDE_PLUGIN_ROOT}" "${COPILOT_PLUGIN_ROOT}" .claude; do if [ -n "$d" ] && [ -f "$d/lib/ptk_run.py" ]; then exec python3 "$d/lib/ptk_run.py" skills/review/scripts/citation_preflight.py --base-branch "$BASE_BRANCH"; fi; done; echo "ptk_run: no plugin root holds lib/ptk_run.py" >&2; exit 2 )
```

- When no plugin root holds the script, run `citation_preflight.py` from the `scripts`
  directory of the loaded skill with the same argument. A script you cannot find is an
  exit 2, not a reason to skip the step.
- Commit first. The checker reads commits, not uncommitted edits.
- Allow the command 10 minutes. It takes seconds on a branch close to its base, and
  minutes on a branch far from it.

## Result

The last line of stdout is `Citation preflight: <STATE>`. Print that line in the report.

| Exit | State | What to do |
|------|-------|------------|
| 0 | `CLEAN`, `NOT APPLICABLE` | Go on. `NOT APPLICABLE` means the base branch holds no checker. |
| 1 | `STALE` | Stop. Each line above the result names a citing file, and often the corrected lines. |
| 2 | `NOT RUN (<reason>)` | Fetch the base branch or clear the named cause, and run it once more. Change no file for it. |

Treat a killed or timed-out run, any other exit code, and a missing result line as exit 2.
A step that did not run never backs a marker, even when an acknowledged `WARN` sets the
verdict.

## Trust

The checker is code, and it comes from `refs/remotes/origin/<base>`, never from the branch
under review. So the base branch must be one you trust to run. A branch that changes the
checker is judged here by the base version, and its own version can still fail at push.

This covers the checker, not this script. The command above tries the plugin roots that the
shell names, then `.claude` of the checkout. A shell can name none, so the checkout's copy
can run even when the plugin is installed, and that copy belongs to the branch. Do not run
`/review` in a checkout whose code you would not run.
