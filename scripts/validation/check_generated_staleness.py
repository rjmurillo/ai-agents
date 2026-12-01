#!/usr/bin/env python3
"""Gate: generated output is stale relative to its sources.

CI has asked this question since REQ-003-005. The canonical CI source is
``.github/workflows/validate-generated-agents.yml``, step "Build-all staleness
check (REQ-003-005)", which runs verbatim::

    uv run python build/scripts/build_all.py --check

``scripts/validation/pre_pr.py`` ran neither. Its only ``build_all.py``
reference was ``validate_no_orphaned_build_deferrals``, which reads the
deferral comments inside that file's source and says nothing about whether the
generated tree matches its inputs. Those are different questions, so a
hand-edit to a generated file passed every local gate and failed in CI.

Measured cost on PR #5059: round-cap wiring was hand-edited into
``src/copilot-cli/skills/pr-babysit/references/pr-autofix.md``, which is generated from
``.claude/skills/pr-babysit/references/pr-autofix.md``. 26 of 26 skill tests passed,
``build/generate_agents.py --validate`` passed (a different generator pair that
does not cover skills), and ``pre_pr.py`` reported unrelated findings only. CI
then showed the generator stripping all 43 lines of the wiring. The feature
would have merged as a silent no-op. Issue #5079.

One check, not an ordered pair (ADR-109 B5)
--------------------------------------------

Before B5, the generated-artifacts rule's "Generator order: sync before
build" section required ``scripts/sync_plugin_lib.py`` to run before
``build/scripts/build_all.py``: ``build_all.py`` read ``.claude/lib/`` and
never populated it, so a change under ``scripts/github_core/`` reached
``src/copilot-cli/lib/`` only once the sync had run first, and running them in
the other order left both scripts exiting 0 with no local signal at all. This
gate used to run both checks, in that order, and stop at the first failure so
a stale ``.claude/lib/`` never produced a meaningless ``build_all`` verdict.

ADR-109 B5 (TASK-035) closed that hazard by construction: ``build_all.py``'s
lib step now renders ``scripts/{hook_utilities,github_core,ai_review_common}/``
directly into every lib plugin tree and binplaces the claude-side copies onto
``.claude/lib/``, in the same run that checks everything else. There is no
second command whose order matters, so this gate runs one child now.
``scripts/sync_plugin_lib.py`` is retired (issue #5790); ``build_all.py`` is
the only entry point.

Bounded deadlines with cleanup-preserving termination
-----------------------------------------------------

``build_all.py --check`` is read-only only because its ``finally`` at
``build/scripts/build_all.py:2279-2284`` restores the generated trees it
snapshotted. ``subprocess.run(timeout=...)`` kills with SIGKILL, which never
runs that block, so a kill landing mid-write leaves partial generated writes
in the caller's worktree (reproduced: 15 dirty paths when killed at the first
observed generated write). An unbounded child is not acceptable either: a
hung generator would stall ``pre_pr.py`` indefinitely for every caller that
is not under the lefthook job cap.

Both constraints are honored by terminating gracefully on deadline: on
expiry the child receives SIGINT, which Python surfaces as
``KeyboardInterrupt``, so the ``finally`` runs and the snapshot is restored;
only if the child ignores that for ``_TERMINATION_GRACE_SECONDS`` does the
kill escalate, with an explicit warning that the tree may hold partial
generated writes. Expiry reports EXTERNAL (exit 3): the tree was never
scored.

The budget is one aggregate for the whole gate, not per row, so the gate's
worst case is bounded below the process cap that contains it: a lefthook cap
kill lands on the whole process tree without the SIGINT path, so the gate must
be done well before the job it runs inside is. The rule is
``_GATE_BUDGET_SECONDS + _TERMINATION_GRACE_SECONDS <= cap / 2``, leaving the
other half for the rest of the sequence.

The cap itself is deliberately not restated here. An earlier revision of this
paragraph quoted ``timeout: 15m (900s)`` and a 450s worst case; both were
correct when written and both were wrong within a day of the cap moving to 4m,
because prose beside a number is a copy nobody runs.
``tests/validation/test_check_generated_staleness_termination.py`` reads the
cap out of the live ``lefthook.yml`` and asserts the inequality, so the numbers
have exactly one home and this text explains the rule rather than restating
them.

The static split alone cannot guarantee the SIGINT deadline fires first: the
gate's clock starts when the sequence reaches it, after every earlier
validation has already spent part of the same outer timer (review round 5).
So the lefthook job also declares the cap it runs under via
``PRE_PR_OUTER_CAP_SECONDS``, and the gate clamps its deadline to the
process's remaining share of that cap, minus the termination grace. If the
earlier validations left less time than one child needs, the gate reports
EXTERNAL without spawning rather than let the outer SIGKILL land mid-write.
The clamp is opt-in by environment on purpose: only the lefthook job knows
it is running under that timer, and a library caller such as pytest imports
this module long before calling it, so an unconditional wall-clock clamp
keyed to import time would misfire there. With the variable unset the
aggregate budget stands alone. ``_PROCESS_START`` is captured at module
import, which under ``pre_pr.py`` happens during process startup because the
sequence registry imports its validators up front; the seconds of skew
against the true process start are noise next to the 30s grace.

Exit codes (ADR-035):
    0 - Success (no staleness detected)
    1 - Logic error (a generator check failed: staleness or a child-reported
        error; the child's own output, echoed above the verdict, names which)
    2 - Config error (invalid repository root, or a checked script is absent)
    3 - External error (a bounded child was killed on deadline expiry)

Failure evidence (issue #6427)
------------------------------

``validate_generated_staleness`` returns a typed ``CheckOutcome`` carrying the
stale count, the first ``MAX_STALE_PATHS_SHOWN`` paths, and a reason code
(``generated.stale`` or ``generated.uncommitted`` for drift, and the shared
``script.failed``, ``script.absent``, and ``timeout`` codes otherwise). A bool reached the summary
as ``reason=legacy.boolean_contract``, and ``_echo_tail`` dropped the header and
first paths of a 306-path list. ``build_all.py --check`` diffs against HEAD, so
a correct uncommitted regeneration is drift to it; the child marks paths that
were already byte-identical, and the gate then says to commit them.
``generated_staleness_report.py`` parses that output.

The gate does not subdivide the child's exit code further on purpose:
``build_all.py`` uses 2 for both configuration errors and staleness, so a
per-cause mapping here would assert precision the child does not provide.
The echoed child output is the discriminator, and the failure message says
so.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from scripts.validation.evidence import (  # noqa: E402
    REASON_SCRIPT_ABSENT,
    REASON_SCRIPT_FAILED,
    REASON_TIMEOUT,
    WORKING_TREE,
    CheckOutcome,
)
from scripts.validation.generated_staleness_report import (  # noqa: E402
    StaleReport,
    echo_stale_summary,
    failure_detail,
    parse_stale_report,
    remedy,
)


class _Status(IntEnum):
    """Gate outcome. The value is the ADR-035 exit code, so the CLI returns
    ``int(status)`` and there is no second mapping table to drift from the
    exit-code table in the module docstring."""

    OK = 0
    DRIFT = 1
    CONFIG = 2
    EXTERNAL = 3


# One row: ADR-109 B5 folded the former scripts/sync_plugin_lib.py hop into
# build_all.py's own lib step, so one child now covers the whole chain. Each
# row is (label, repo-relative script path).
_CHECKS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("build_all.py --check", ("build", "scripts", "build_all.py")),
)

# One aggregate budget for the whole gate, shared across the rows, sized for
# a loaded machine per ci-scripts.md MUST 16 (measured standalone: ~4.4s for
# build_all, ~1s for sync, re-measured at 1s on a 4-CPU container) while
# fitting inside the outer lefthook cap with room for cleanup and the rest of
# the sequence (module docstring). A test pins budget + grace against the live
# lefthook.yml cap.
#
# Was 420s, a 100x margin over the work. That margin was not free: budget plus
# grace must fit in half the outer cap, so it held `pre-pr-validation` at a 15m
# cap and put 900s of a declared worst case behind a gate that runs in a second.
# 60s keeps roughly 12x headroom, at the top of the 9x to 15x in-hook inflation
# MUST-16 records for this graph, and lets the cap fall to 4m. An intermediate
# revision of this comment described 120s and a 3m cap and outlived both.
_GATE_BUDGET_SECONDS = 60.0

# How long a child gets to honor SIGINT and finish its cleanup before the
# kill escalates. build_all's restore is file copies measured in fractions of
# a second; 30s is generous without turning a hang into a long stall.
_TERMINATION_GRACE_SECONDS = 30.0

# Set by the lefthook pre-pr-validation job to the cap it runs under, in
# seconds. When present, the gate's deadline is clamped to this process's
# remaining share of that cap (module docstring, "Bounded deadlines with
# cleanup-preserving termination"). The test that parses the live
# lefthook.yml pins the declared value to the job's actual timeout.
_OUTER_CAP_ENV = "PRE_PR_OUTER_CAP_SECONDS"

# Approximates the outer timer's start; see the module docstring for why
# import time is close enough under pre_pr.py and why the clamp is opt-in.
_PROCESS_START = time.monotonic()

_MAX_OUTPUT_LINES = 40

GATE_NAME = "Generated Artifact Staleness"
_SCOPE = "generated trees vs HEAD (build_all.py --check)"

#: ``a.b`` reason codes this gate adds to the shared set in ``evidence.py``.
REASON_GENERATED_STALE = "generated.stale"
REASON_GENERATED_UNCOMMITTED = "generated.uncommitted"


def _decode(stream: bytes | str | None) -> str:
    """Normalize ``TimeoutExpired`` payloads, which are bytes or str by path.

    Same quirk ``scripts/validation/subprocess_runner.py`` handles for its own
    callers: the exception carries whatever the pipe held when the kill
    landed. That module's runner is not imported here because its signature
    requires a timeout, which is the one thing the ``build_all`` row must not
    have.
    """
    if stream is None:
        return ""
    if isinstance(stream, bytes):
        return stream.decode("utf-8", errors="replace")
    return stream


def _echo_tail(output: str) -> None:
    """Print the tail of a child's combined output, bounded against flooding.

    The tail, not the head. ``build_all.py`` writes several hundred lines of
    per-file generation progress to stdout and its ``STALENESS DETECTED`` block
    to stderr, so a head-bounded echo shows the progress and drops the reason.
    Callers concatenate stdout then stderr, which puts the diagnosis last.
    """
    text = output.strip()
    if not text:
        return
    lines = text.splitlines()
    if len(lines) > _MAX_OUTPUT_LINES:
        print(f"  ... {len(lines) - _MAX_OUTPUT_LINES} earlier line(s) omitted")
    for line in lines[-_MAX_OUTPUT_LINES:]:
        print(line)
    sys.stdout.flush()


def _run_check(script: Path, repo_root: Path, timeout: float) -> tuple[int | None, str]:
    """Run one generator in ``--check`` mode. Returns (exit code, output).

    A deadline expiry is an external failure, not a pass: the caller must not
    read a terminated child as a clean tree. The exit code is ``None`` on
    expiry so the caller can distinguish "the child reported drift" from "the
    child was never allowed to finish". Partial output the child already
    flushed is preserved with the expiry marker appended, not discarded.

    Termination is graceful on purpose (module docstring, "Bounded deadlines
    with cleanup-preserving termination"): SIGINT first so the child's
    ``finally`` blocks run, kill only after the grace window, with a warning
    that the tree may then hold partial generated writes. On non-POSIX hosts
    ``terminate()`` stands in for SIGINT.
    """
    proc = subprocess.Popen(
        [sys.executable, str(script), "--check"],
        cwd=repo_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
        return proc.returncode, (stdout or "") + (stderr or "")
    except subprocess.TimeoutExpired as exc:
        partial = _decode(exc.stdout) + _decode(exc.stderr)
        if os.name == "posix":
            proc.send_signal(signal.SIGINT)
        else:
            proc.terminate()
        try:
            late_out, late_err = proc.communicate(timeout=_TERMINATION_GRACE_SECONDS)
            partial += _decode(late_out) + _decode(late_err)
            cleanup_note = "child honored the interrupt and finished cleanup"
        except subprocess.TimeoutExpired:
            proc.kill()
            late_out, late_err = proc.communicate()
            partial += _decode(late_out) + _decode(late_err)
            cleanup_note = (
                "child ignored the interrupt and was killed; the tree may "
                "hold partial generated writes, check git status"
            )
        return None, (partial + f"\n{script.name} --check exceeded {timeout}s ({cleanup_note})")


def _remaining(deadline: float) -> float:
    """Seconds left before the gate's aggregate deadline."""
    return deadline - time.monotonic()


def _clamped_budget(now: float) -> float:
    """The aggregate budget, clamped to the outer cap's remainder when set.

    A malformed value warns and disables the clamp instead of failing: the
    clamp is a tightening of an already-bounded gate, so a typo in a hook
    configuration must not block every contributor's push. The warning is
    the loud part; the aggregate budget still bounds the gate.
    """
    raw = os.environ.get(_OUTER_CAP_ENV)
    if raw is None:
        return _GATE_BUDGET_SECONDS
    try:
        outer_cap = float(raw)
    except ValueError:
        print(
            f"[WARN] {_OUTER_CAP_ENV}={raw!r} is not a number; the outer-cap"
            f" clamp is disabled for this run and the aggregate"
            f" {_GATE_BUDGET_SECONDS}s budget stands alone.",
            file=sys.stderr,
        )
        return _GATE_BUDGET_SECONDS
    outer_remaining = outer_cap - (now - _PROCESS_START) - _TERMINATION_GRACE_SECONDS
    return min(_GATE_BUDGET_SECONDS, outer_remaining)


@dataclass(frozen=True, slots=True)
class _Verdict:
    """The gate outcome plus what the failure summary needs to say it.

    ``status`` is the ADR-035 CLI result. ``examined`` is how many generator
    checks ran. ``report`` holds the stale paths and hint parsed from a failed
    child; it is empty for every other status.
    """

    status: _Status
    examined: int
    report: StaleReport = StaleReport()


def _echo_failure(output: str) -> StaleReport:
    """Print a failed child's diagnosis and return what was parsed from it.

    The stale-path lines are summarised by :func:`echo_stale_summary` and
    removed from the tail, so the 40 tail lines go to the diagnosis (a
    generator error, a surface-parity finding) instead of to 40 repeated paths.
    """
    report = parse_stale_report(output)
    echo_stale_summary(report)
    _echo_tail("\n".join(report.other) if report.paths else output)
    return report


def _evaluate(repo_root: Path) -> _Verdict:
    """Run the gate for ``repo_root`` and return the verdict.

    Fails closed when a checked script is absent, and reports that as CONFIG
    rather than DRIFT: an absent script means the gate could not run and the
    script needs restoring, where the drift remedy (regenerate and commit)
    would be the wrong action. A silent skip would defeat the point of
    registering the gate.

    Prints the examined count next to the failure count so a caller can tell
    "no drift across two checks" from "nothing was checked"
    (.claude/skills/ai-agents-validation-and-qa/references/rule-ci-scripts.md
    MUST 11 and MUST 12).
    """
    examined = 0
    start = time.monotonic()
    deadline = start + _clamped_budget(start)
    for label, parts in _CHECKS:
        budget = _remaining(deadline)
        if budget <= 0:
            print(
                f"[FAIL] gate deadline reached before {label} ran; the tree"
                f" was never scored. The deadline is the aggregate budget"
                f" ({_GATE_BUDGET_SECONDS}s), clamped to this process's"
                f" remaining share of the outer cap when {_OUTER_CAP_ENV} is"
                f" set. Examined {examined} of {len(_CHECKS)} checks.",
                file=sys.stderr,
            )
            return _Verdict(_Status.EXTERNAL, examined)
        script = repo_root.joinpath(*parts)
        if not script.is_file():
            print(
                f"[ERROR] {script} is absent; the generated-staleness gate "
                f"cannot run. Examined {examined} of {len(_CHECKS)} checks.",
                file=sys.stderr,
            )
            return _Verdict(_Status.CONFIG, examined)

        exit_code, output = _run_check(script, repo_root, budget)
        examined += 1
        if exit_code == 0:
            continue

        # Only on failure. A clean run's several hundred lines of generator
        # progress would bury every other gate's output in pre_pr.py.
        report = _echo_failure(output)
        remaining = len(_CHECKS) - examined
        unrun = (
            f" The remaining {remaining} check(s) did not run: their input is not yet known good."
            if remaining
            else ""
        )
        if exit_code is None:
            print(
                f"[FAIL] {label} was killed on timeout; the tree was never "
                f"scored. Examined {examined} of {len(_CHECKS)} checks.{unrun}",
                file=sys.stderr,
            )
            return _Verdict(_Status.EXTERNAL, examined)
        print(
            f"[FAIL] {label} failed (exit {exit_code}). "
            f"Examined {examined} of {len(_CHECKS)} checks.{unrun}",
            file=sys.stderr,
        )
        print(remedy(report), file=sys.stderr)
        return _Verdict(_Status.DRIFT, examined, report)

    elapsed = time.monotonic() - start
    print(
        f"generated staleness: 0 stale in {examined} generator check(s)"
        f" examined ({elapsed:.1f}s of {_GATE_BUDGET_SECONDS:.0f}s budget)"
    )
    return _Verdict(_Status.OK, examined)


def check_generated_staleness(repo_root: Path) -> _Status:
    """Return the gate outcome for ``repo_root`` (see :func:`_evaluate`)."""
    return _evaluate(repo_root).status


def _outcome_for(verdict: _Verdict) -> CheckOutcome:
    """Map a verdict onto the typed evidence contract (issue #5635)."""
    status = verdict.status
    if status is _Status.OK:
        return CheckOutcome.passed(
            GATE_NAME, revision=WORKING_TREE, scope=_SCOPE, examined=verdict.examined
        )
    if status is _Status.CONFIG:
        return CheckOutcome.blocked(
            GATE_NAME,
            reason=REASON_SCRIPT_ABSENT,
            scope=_SCOPE,
            detail="build/scripts/build_all.py is absent, so the gate could not run.",
        )
    if status is _Status.EXTERNAL:
        return CheckOutcome.unknown(
            GATE_NAME,
            reason=REASON_TIMEOUT,
            scope=_SCOPE,
            examined=verdict.examined,
            detail="build_all.py --check hit the gate deadline; the tree was never scored.",
        )
    report = verdict.report
    if not report.paths:
        reason = REASON_SCRIPT_FAILED
    elif report.uncommitted_only:
        reason = REASON_GENERATED_UNCOMMITTED
    else:
        reason = REASON_GENERATED_STALE
    return CheckOutcome.failed(
        GATE_NAME,
        reason=reason,
        revision=WORKING_TREE,
        scope=_SCOPE,
        examined=verdict.examined,
        findings=len(report.paths) or 1,
        detail=failure_detail(report),
    )


def validate_generated_staleness(repo_root: Path) -> CheckOutcome:
    """Registry entry point for ``pre_pr_sequence``.

    Returns the typed outcome, not a bool, so the summary never reads
    ``legacy.boolean_contract`` (issue #6427). The CLI keeps the ADR-035
    ``_Status``: exit 1 (drift), 2 (missing script), and 3 (killed child) are
    three remedies and a boolean carries one.
    """
    return _outcome_for(_evaluate(repo_root))


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns an ADR-035 exit code."""
    args = argv if argv is not None else sys.argv[1:]
    repo_root = Path(args[0]).resolve() if args else Path(__file__).resolve().parents[2]
    if not repo_root.is_dir():
        print(f"[FAIL] Invalid repository root: {repo_root}", file=sys.stderr)
        return int(_Status.CONFIG)
    return int(check_generated_staleness(repo_root))


if __name__ == "__main__":
    raise SystemExit(main())
