#!/usr/bin/env python3
"""Run the ship checks that have one right answer: tree, reviewed, pipeline.

Phase 2 and the discharge phase of the ship driver (ADR-127). Security scan
and tests stay with the model, because their findings need judgment.

Each requested check prints one ``CHECK: <name>=<state> [detail]`` line.
States: tree clean|dirty; reviewed PASS|FAIL|SKIPPED|ADVISORY;
pipeline PASS|FAIL|PENDING|DEFERRED.

Terminal line:
  any FAIL or tree=dirty -> STOP: check-failed, exit 1
  pipeline PENDING    -> NEXT: rerun-pipeline (the stored deadline carries over)
  pipeline DEFERRED   -> NEXT: publish-then-discharge (contributor: NEXT: report)
  all clear           -> NEXT: write-body (owner) or NEXT: report

Exit codes (ADR-035): 0 NEXT, 1 logic STOP, 2 config STOP, 3 external STOP,
4 auth STOP.
"""

from __future__ import annotations

import importlib.util
import re
import signal
import sys
import time
from pathlib import Path
from typing import TYPE_CHECKING, Literal, overload

if TYPE_CHECKING:
    import argparse

    import _ship_common as common
    import _ship_pipeline as pipeline_mod
    import ship_detect as detect_mod
    from _ship_pipeline import Check, check_pipeline
    from ship_detect import Context, Halt
else:
    _HERE = Path(__file__).resolve(strict=True).parent  # the real entry, never a symlink's dir
    if "_ship_common" not in sys.modules:  # pragma: no cover - fresh interpreter only
        _s = importlib.util.spec_from_file_location("_ship_common", _HERE / "_ship_common.py")
        _s.loader.exec_module(
            sys.modules.setdefault("_ship_common", importlib.util.module_from_spec(_s))
        )
    common = sys.modules["_ship_common"]
    detect_mod = common.load_sibling("ship_detect")
    pipeline_mod = common.load_sibling("_ship_pipeline")
    # One Halt type across the ship scripts, so a detect-side halt reads as a halt here.
    Halt = detect_mod.Halt
    Check = pipeline_mod.Check
    check_pipeline = pipeline_mod.check_pipeline

SCRIPT = "ship_preflight.py"
CHECKS = ("tree", "reviewed", "pipeline")
REASONS = detect_mod.REASONS | frozenset(
    {
        "check-failed",
        "validator-missing",
        "validator-config",
        "checks-query-failed",
        "pipeline-query-failed",
        "deadline-unstored",
    }
)
TOTAL_WAIT_SECONDS = 1800
DEFAULT_CALL_WAIT = 480
MAX_CALL_WAIT = 540
AXIS_RE = re.compile(r"^[a-z][a-z0-9-]*$")
# Axis names use the character class of ``_MARKER_VALUE_RE`` in the review skill's
# validate_review_marker.py, so a name the validator accepts is never cut short here.
# test_pass_axes_grammar_matches_the_marker_validator fails when the two differ.
# Looser than canonical: comma placement is not checked, because only a list the
# validator accepted reaches this pattern.
_PASS_AXES_RE = re.compile(r"/review@([A-Za-z0-9_,-]+)")


def check_tree(root: Path) -> Check | Halt:
    """Clean or dirty, ignoring the scratch directory the ship scripts write to.

    Returns:
        A clean or dirty check, or a Halt when ``git status`` fails.
    """
    scratch = f":(exclude){common.SCRATCH_REL.as_posix()}"
    done = common.git(["status", "--porcelain", "--", ".", scratch], cwd=root)
    if done.returncode != 0:
        cause = common.cause_line(done.stderr, "git status failed")
        gave_no_result = done.returncode in common.NO_RESULT_CODES
        code = common.EXIT_EXTERNAL if gave_no_result else common.EXIT_CONFIG
        return Halt("no-repo", code, cause)
    entries = [line for line in done.stdout.splitlines() if line.strip()]
    if not entries:
        return Check("tree", "clean")
    return Check("tree", "dirty", f"files={len(entries)}")


def draft_exempt(ctx: Context, *, draft: bool) -> bool:
    """Return whether ``--draft`` may skip the marker check.

    Only a new draft PR, or an open PR the host reports as a draft, is
    exempt. An existing non-draft PR, or one whose draft state is unknown,
    still needs the review marker, because a push there lands on a PR that
    can merge.

    Returns:
        True when ``--draft`` skips the marker check.
    """
    return draft and (ctx.pr is None or bool(ctx.pr_draft))


def check_reviewed(ctx: Context, *, draft: bool, require_axes: list[str]) -> Check | Halt:
    exempt = draft_exempt(ctx, draft=draft)
    if require_axes and (exempt or ctx.mode == "contributor"):
        return Check(
            "reviewed",
            "FAIL",
            "required axes cannot be verified without a review marker: " + ",".join(require_axes),
        )
    if exempt:
        return Check("reviewed", "SKIPPED", "draft")
    if ctx.mode == "contributor":
        return Check("reviewed", "ADVISORY", "contributor mode: attest the review in the report")
    refused = f"draft exemption refused: PR {ctx.pr} is not a verified draft" if draft else ""
    validator = common.skill_script("review", "validate_review_marker.py")
    if not validator.is_file():
        return Halt("validator-missing", common.EXIT_CONFIG, "review skill validator not found")
    argv = [sys.executable, "-I", str(validator), "--ref", "HEAD", "--repo-root", str(ctx.root)]
    for axis in require_axes:
        argv.extend(["--require-axis", axis])
    done = common.run(argv, cwd=ctx.root)
    if done.returncode == 0:
        match = _PASS_AXES_RE.search(done.stdout)
        if match is None:
            # Exit 0 with no axis list leaves the coverage unknown, and unknown is never a PASS.
            detail = "validator exit 0 named no reviewed axes; review coverage is unknown"
            return Halt("validator-config", common.EXIT_CONFIG, detail)
        # The spec shape is ``axes=<list>``, so a refusal note follows it.
        axes = match.group(1)
        return Check("reviewed", "PASS", f"axes={axes}" + (f"; {refused}" if refused else ""))
    if done.returncode == 1:
        lines = [line for line in done.stderr.splitlines() if line.strip()]
        cause = lines[-1] if lines else "no valid review marker"
        return Check("reviewed", "FAIL", f"{refused}; {cause}" if refused else cause)
    return _no_verdict(done)


def _no_verdict(done: common.Completed) -> Halt:
    """Stop for a validator result that is neither a pass nor a refusal.

    Returns:
        Exit 3 when the validator gave no verdict: a signal, a timeout, or a failed start.
        Exit 2 for any other code.
    """
    if done.returncode < 0:
        # A negative code is the signal that killed the child, so it carries no verdict.
        name = {item.value: item.name for item in signal.Signals}.get(-done.returncode, "unknown")
        detail = f"validator killed by signal {-done.returncode} ({name})"
        return Halt("validator-config", common.EXIT_EXTERNAL, f"{detail}; no review verdict")
    last = [line for line in done.stderr.splitlines() if line.strip()][-1:]
    detail = f"validator exit {done.returncode}" + (f": {last[0]}" if last else "")
    if done.returncode in common.NO_RESULT_CODES:
        # A timeout or a child that could not start gave no verdict either.
        return Halt("validator-config", common.EXIT_EXTERNAL, f"{detail}; no review verdict")
    return Halt("validator-config", common.EXIT_CONFIG, detail)


def build_parser() -> common.ResultParser:
    parser = common.ResultParser(prog=SCRIPT, description="Run the fixed ship checks.")
    parser.add_argument("--check", action="append", choices=CHECKS, required=True)
    parser.add_argument("--base", default=None)
    parser.add_argument("--pr", type=int, default=None, help="PR to check (discharge phase)")
    parser.add_argument(
        "--draft",
        action="store_true",
        help="Skip the marker check for a new draft PR or a host-reported draft PR only",
    )
    parser.add_argument("--require-axis", action="append", default=[])
    parser.add_argument("--deadline", type=int, default=None, help="PENDING run's epoch second")
    parser.add_argument("--wait-seconds", type=int, default=DEFAULT_CALL_WAIT)
    common.add_output_format_arg(parser)
    return parser


def _validate(args: argparse.Namespace) -> str | None:
    if (error := detect_mod.base_arg_error(args.base)) is not None:
        return error
    if args.pr is not None and args.pr <= 0:
        return "--pr must be a positive integer"
    if args.deadline is not None and args.deadline > int(time.time()) + TOTAL_WAIT_SECONDS:
        return "--deadline must be the PIPELINE_DEADLINE value a PENDING run printed"
    if not 0 <= args.wait_seconds <= MAX_CALL_WAIT:
        return f"--wait-seconds must be 0 to {MAX_CALL_WAIT}"
    return _list_problem(args)


def _list_problem(args: argparse.Namespace) -> str | None:
    """Check the repeatable options: the axis names, then the checks.

    Returns:
        The first problem found, or None when both lists are valid.
    """
    if not all(AXIS_RE.fullmatch(axis) for axis in args.require_axis):
        return "--require-axis must be a lowercase axis name"
    repeated = len(set(args.check)) != len(args.check)
    return "--check repeats a check" if repeated else None


@overload
def bound_deadline(
    ctx: Context, pr: int | None, requested: int | None, *, store: Literal[False] = False
) -> int:
    """Read the deadline; a read-only call always yields one."""


@overload
def bound_deadline(
    ctx: Context, pr: int | None, requested: int | None, *, store: Literal[True]
) -> int | None:
    """Store the deadline; None when it could not be stored."""


def bound_deadline(
    ctx: Context, pr: int | None, requested: int | None, *, store: bool = False
) -> int | None:
    """The 30-minute pipeline deadline for this PR and HEAD.

    The window starts when a pipeline check first returns PENDING, which
    stores it in a scratch state file keyed by host, PR, and HEAD. Later calls
    read that file, so a rerun or an omitted --deadline cannot extend it. A
    call that only reads (``store`` false) never starts the window. A
    --deadline can only shorten it. None means the window could not be
    stored, so a rerun could extend it.

    Returns:
        The deadline as an epoch second, or None when it could not be stored.
    """
    window = int(time.time()) + TOTAL_WAIT_SECONDS
    stored: int | None = window
    if pr is not None:
        name = f"ship-deadline-{ctx.host}-{pr}-{ctx.head[:12]}.txt"
        stored = common.stored_int(ctx.root, name, window, store=store)
    if stored is None or requested is None:
        return stored
    return min(stored, requested)


def _target_pr(ctx: Context, args: argparse.Namespace) -> tuple[int | None, bool]:
    """Pick the PR to check, and whether the check runs after a publish.

    Returns:
        The PR number, from ``--pr`` when given, else the open PR; and whether ``--pr`` was given.
    """
    return (args.pr if args.pr is not None else ctx.pr), args.pr is not None


def _run_check(
    name: str, ctx: Context, args: argparse.Namespace, wait_seconds: int, deadline: int
) -> Check | Halt:
    """Run one named check. A pipeline still pending past the deadline is a FAIL.

    Returns:
        The check, or a Halt that stops the run.
    """
    match name:
        case "tree":
            return check_tree(ctx.root)
        case "reviewed":
            return check_reviewed(ctx, draft=args.draft, require_axes=args.require_axis)
    pr, after_publish = _target_pr(ctx, args)
    outcome = check_pipeline(ctx, pr, wait_seconds, after_publish=after_publish)
    if isinstance(outcome, Check) and outcome.state == "PENDING" and time.time() >= deadline:
        waited = f"{TOTAL_WAIT_SECONDS // 60} minutes"
        return Check("pipeline", "FAIL", f"still pending after {waited}: {outcome.detail}")
    return outcome


def _terminal(
    result: common.Result,
    checks: list[Check],
    deadline: int,
    *,
    ends_on_report: bool,
    contributor: bool,
) -> common.Result:
    """Set the terminal line from the check states.

    Returns:
        ``result`` with its terminal line set.
    """
    failed = [check.name for check in checks if check.failed]
    states = {check.name: check.state for check in checks}
    if failed:
        return result.stop("check-failed", common.EXIT_LOGIC, ",".join(failed))
    if states.get("pipeline") == "PENDING":
        result.add("PIPELINE_DEADLINE", deadline)
        return result.next("rerun-pipeline")
    if states.get("pipeline") == "DEFERRED":
        # A contributor never publishes, so a deferred pipeline only reports.
        return result.next("report" if contributor else "publish-then-discharge")
    return result.next("report" if ends_on_report else "write-body")


def run(argv: list[str]) -> tuple[common.Result, str, Path | None]:
    result = common.Result(SCRIPT, REASONS)
    try:
        args = build_parser().parse_args(argv)
    except common.UsageError as exc:
        return result.stop("bad-arguments", common.EXIT_CONFIG, exc), common.peek_format(argv), None
    fmt = common.resolve_format(args.output_format)
    problem = _validate(args)
    if problem:
        return result.stop("bad-arguments", common.EXIT_CONFIG, problem), fmt, None
    ctx = detect_mod.detect(base=args.base)
    if isinstance(ctx, detect_mod.Halt):
        return result.stop(ctx.reason, ctx.code, ctx.detail), fmt, common.repo_root()
    detect_mod.add_context_lines(result, ctx)
    pr, after_publish = _target_pr(ctx, args)
    deadline = bound_deadline(ctx, pr, args.deadline)
    wait_seconds = max(0, min(args.wait_seconds, deadline - int(time.time())))

    checks: list[Check] = []
    for name in args.check:
        outcome = _run_check(name, ctx, args, wait_seconds, deadline)
        if isinstance(outcome, Halt):
            return result.stop(outcome.reason, outcome.code, outcome.detail), fmt, ctx.root
        checks.append(outcome)
        result.add("CHECK", f"{outcome.name}={outcome.state} {outcome.detail}".rstrip())
    if any(check.name == "pipeline" and check.state == "PENDING" for check in checks):
        stored = bound_deadline(ctx, pr, args.deadline, store=True)
        if stored is None:
            detail = f"cannot store the pipeline deadline under {common.SCRATCH_REL.as_posix()}"
            return result.stop("deadline-unstored", common.EXIT_CONFIG, detail), fmt, ctx.root
        deadline = stored
    contributor = ctx.mode == "contributor"
    ends_on_report = after_publish or contributor
    return (
        _terminal(result, checks, deadline, ends_on_report=ends_on_report, contributor=contributor),
        fmt,
        ctx.root,
    )


def main(argv: list[str] | None = None) -> int:
    result, fmt, root = run(argv if argv is not None else sys.argv[1:])
    return common.emit(result, fmt, root)


if __name__ == "__main__":
    raise SystemExit(main())
