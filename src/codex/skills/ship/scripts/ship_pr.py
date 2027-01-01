#!/usr/bin/env python3
"""Create the feature branch, prepare and check the PR body, push, and open the PR.

Phases 3 and 4 of the ship driver (ADR-127). The driver handles PR publication
after the model writes the body (#7587). Subcommands:

  branch  --name <type>/<slug>       create and switch to a feature branch
  prepare [--base B]                 allocate the scratch body file
  check   --title T --body-file F    title, body, paths-in-diff, ADO rules
  publish --title T --body-file F    push, then create the PR (or reuse one)

The host create lives in ``_ship_pr_create.py``.

``publish`` refuses contributor mode, a base branch, a dirty tree, an
unreviewed HEAD, and any failed ``check``. ``--draft`` skips the review
marker only for a new draft PR or an open PR the host reports as a draft. It never creates a commit and
never force-pushes: a rejected push is ``STOP: push-rejected`` for a human.
It pushes the commit id on the ``HEAD:`` line, the one the review gate judged.
A commit made later stays local, and a ``WARNING:`` line names it.
A failed push saves its output, hooks included, and ``PUSH_LOG:`` names the file.
``--background`` gives the push up to an hour for slow pre-push hooks. Pass it
only from a background command with a host time limit above 4140 seconds: the
host ends a foreground call at 600 seconds.
On Azure DevOps it passes only ``--title``, ``--description @<checked file>``,
``--source-branch``, ``--target-branch``, ``--draft``, and ``--output json``,
and stops when the returned description is still the ``@path`` text.

Exit codes (ADR-035): 0 NEXT, 1 logic STOP, 2 config STOP, 3 external STOP,
4 auth STOP.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import _ship_common as common
    import _ship_pr_create as create_mod
    import _ship_signals as signals_mod
    import ship_detect as detect_mod
    import ship_pr_checks as checks_mod
    import ship_preflight as preflight_mod
    from ship_detect import Context, Halt
    from ship_pr_checks import run_checks, split_not_run
else:
    _HERE = Path(__file__).resolve(strict=True).parent  # the real entry, never a symlink's dir
    if "_ship_common" not in sys.modules:  # pragma: no cover - fresh interpreter only
        _s = importlib.util.spec_from_file_location("_ship_common", _HERE / "_ship_common.py")
        _s.loader.exec_module(
            sys.modules.setdefault("_ship_common", importlib.util.module_from_spec(_s))
        )
    common = sys.modules["_ship_common"]
    detect_mod = common.load_sibling("ship_detect")
    preflight_mod = common.load_sibling("ship_preflight")
    checks_mod = common.load_sibling("ship_pr_checks")
    create_mod = common.load_sibling("_ship_pr_create")
    signals_mod = common.load_sibling("_ship_signals")
    Halt = detect_mod.Halt
    # The title, body, and paths checks live in ship_pr_checks.py.
    run_checks = checks_mod.run_checks
    split_not_run = checks_mod.split_not_run

SCRIPT = "ship_pr.py"
REASONS = preflight_mod.REASONS | frozenset(
    {
        "bad-branch-name",
        "branch-create-failed",
        "prepare-failed",
        "bad-body-file",
        "contributor-mode",
        "tree-dirty",
        "head-not-reviewed",
        "push-rejected",
        "push-failed",
        "push-interrupted",
        "push-locked",
        "pr-create-failed",
        "description-upload-failed",
        "paths-not-checked",
    }
)
BODY_MARKER = checks_mod.BODY_MARKER
# The push takes the time left in the run budget, less PR_RESERVE_SECONDS for the PR
# create. common.run clamps each call to the time left and refuses a spent budget.
# A timeout kills the push's hooks.
PUSH_TIMEOUT_SECONDS = 540
# The push limit for ``publish --background``, for slow pre-push hooks. The run may then
# take 4140 seconds, so the background command needs a host time limit above that.
BACKGROUND_PUSH_SECONDS = 3600
PR_RESERVE_SECONDS = 120
_UNSURE_PUSH_NOTE = "check the remote, then rerun publish"
_LOCK_BUSY = "another push of this branch holds the shared push lock; rerun publish after it ends"
_OBJECT_ID_RE = re.compile(r"(?!0+$)(?:[0-9a-f]{40}|[0-9a-f]{64})")
_BRANCH_RE = re.compile(
    r"^(feat|fix|docs|refactor|test|chore|ci|build|perf|style|revert)/[a-z0-9][a-z0-9-]{1,60}$"
)
_REJECTED_SIGNALS = ("[rejected]", "non-fast-forward", "fetch first", "updates were rejected")
_PUSH_AUTH_SIGNALS = (
    "authentication failed",
    "permission denied",
    "could not read username",
    "returned error: 403",
    "http 403",
)


def cmd_branch(args: argparse.Namespace, result: common.Result, root: Path) -> common.Result:
    if not _BRANCH_RE.fullmatch(args.name):
        return result.stop("bad-branch-name", common.EXIT_LOGIC, "use <type>/<3-5-word-slug>")
    done = common.git(["switch", "-c", args.name], cwd=root)
    if done.returncode != 0:
        return result.stop("branch-create-failed", common.EXIT_LOGIC, done.stderr.strip()[:200])
    result.add("BRANCH", args.name)
    return result.next("commit-then-review")


# Prints the base-ref seed from prepare_pr_body (argv: helper, root, base ref or "").
# It runs as a child through common.run, so child_env, the run budget, and the
# exit-code mapping apply, as they do to new_pr.py off Windows.
_SEED_CHILD = (
    "import importlib.util as u, pathlib, sys\n"
    "sys.stdout.reconfigure(encoding='utf-8')\n"
    "s = u.spec_from_file_location('prepare_pr_body', sys.argv[1])\n"
    "m = u.module_from_spec(s)\n"
    "s.loader.exec_module(m)\n"
    "try:\n"
    "    sys.stdout.write(m._seed_content(pathlib.Path(sys.argv[2]), sys.argv[3] or None))\n"
    "except m.PreparePrBodyError as exc:\n"
    "    sys.exit(str(exc))\n"
)


def _base_ref(base: str | None) -> str:
    """``origin/<base>`` as new_pr.py builds it, or "" for the default base ref.

    Returns:
        The ref, or an empty string for the default base.
    """
    if not base:
        return ""
    return base if base.startswith("origin/") else f"origin/{base}"


def _windows_body_file(args: argparse.Namespace, result: common.Result, root: Path) -> Path | None:
    """Seed a body file through the guarded scratch writer; None after a STOP.

    Returns:
        The path of the new body file, or None after a STOP.
    """
    helper = common.skill_script("github", "pr", "prepare_pr_body.py")
    if not helper.is_file():
        result.stop("prepare-failed", common.EXIT_CONFIG, "prepare_pr_body.py not found")
        return None
    argv = [sys.executable, "-I", "-c", _SEED_CHILD, str(helper), str(root), _base_ref(args.base)]
    done = common.run(argv, cwd=root)
    if done.returncode != 0:
        external = done.returncode in common.NO_RESULT_CODES or "cannot run git" in done.stderr
        code = common.EXIT_EXTERNAL if external else common.EXIT_CONFIG
        result.stop("prepare-failed", code, common.cause_line(done.stderr, "seed failed"))
        return None
    path = common.write_private(root, "pr-body", ".md", done.stdout)
    if path is None:
        result.stop("prepare-failed", common.EXIT_CONFIG, "scratch directory is unsafe")
    return path


def cmd_prepare(args: argparse.Namespace, result: common.Result, root: Path) -> common.Result:
    if common.on_windows():
        # The seed child runs git, which CreateProcess may find in the checkout first.
        unsafe = detect_mod.unsafe_checkout(root)
        if unsafe is not None:
            return result.stop(unsafe.reason, unsafe.code, unsafe.detail)
        path = _windows_body_file(args, result, root)
        if path is None:
            return result
        result.add("BODY_FILE", path.relative_to(root.resolve()).as_posix())
        return result.next("write-body")
    helper = create_mod.new_pr()
    if not helper.is_file():
        return result.stop("prepare-failed", common.EXIT_CONFIG, "new_pr.py not found")
    argv = [sys.executable, "-I", str(helper), "--prepare-body-file"]
    if args.base:
        argv.extend(["--base", args.base])
    done = common.run(argv, cwd=root)
    path_text = done.stdout.strip().splitlines()[-1:] if done.stdout.strip() else []
    if done.returncode != 0 or not path_text:
        code = (
            common.EXIT_EXTERNAL
            if done.returncode in common.NO_RESULT_CODES
            else common.EXIT_CONFIG
        )
        return result.stop("prepare-failed", code, done.stderr.strip()[-200:])
    result.add("BODY_FILE", path_text[0])
    return result.next("write-body")


def _detect(args: argparse.Namespace, result: common.Result) -> Context | None:
    ctx = detect_mod.detect(base=args.base)
    if isinstance(ctx, Halt):
        result.stop(ctx.reason, ctx.code, ctx.detail)
        return None
    detect_mod.add_context_lines(result, ctx, pr_key="PR_AT_PREFLIGHT")
    return ctx


def _read_body(body: Path, result: common.Result) -> str | None:
    """Read a body file as strict UTF-8; None after ``STOP: bad-body-file``.

    A lossy decode would publish U+FFFD in place of the author's bytes.

    Returns:
        The body text, or None after a STOP.
    """
    try:
        return body.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        result.stop("bad-body-file", common.EXIT_CONFIG, "body file is not UTF-8")
        return None


def _body_file(args: argparse.Namespace, result: common.Result, ctx: Context) -> Path | None:
    body = common.confine_body_file(args.body_file, ctx.root)
    if body is None:
        result.stop(
            "bad-body-file",
            common.EXIT_CONFIG,
            "body file must be a regular file in the scratch directory",
        )
        return None
    return body if _read_body(body, result) is not None else None


def cmd_check(args: argparse.Namespace, result: common.Result, _root: Path) -> common.Result:
    ctx = _detect(args, result)
    if ctx is None:
        return result
    body = _body_file(args, result, ctx)
    if body is None:
        return result
    failed, paths_not_run = split_not_run(run_checks(ctx, args.title, body, result))
    if failed:
        return result.stop("check-failed", common.EXIT_LOGIC, ",".join(failed))
    return result.next("compare-paths-by-hand" if paths_not_run else "publish")


def _push(ctx: Context, result: common.Result, limit: float) -> bool:
    """Push under the shared per-branch push lock, so the commit guard sees the push.

    Returns:
        True when the push succeeded; False after a STOP.
    """
    with common.push_lock(ctx.branch, lambda cause: result.add("PUSH_LOCK_CAUSE", cause)) as lock:
        if lock == "busy":
            result.stop("push-locked", common.EXIT_EXTERNAL, _LOCK_BUSY)
            return False
        result.add("PUSH_LOCK", lock)
        printed: list[str] = []  # stays empty when no push ran
        pushed = _push_now(ctx, result, limit, printed)
        if printed and not pushed:
            title = f"push {ctx.head} to {ctx.branch}"
            # A signal during the write must not cost the STOP line: publish ends here anyway.
            with contextlib.suppress(KeyboardInterrupt, SystemExit), signals_mod.Cancellation():
                path, cause = create_mod.write_push_log(ctx.root, title, printed)
                result.add("PUSH_LOG", path)
                if cause:
                    result.add("PUSH_LOG_CAUSE", cause)
        return pushed


def _push_now(ctx: Context, result: common.Result, limit: float, printed: list[str]) -> bool:
    """Push ``ctx.head``, the commit the review gate judged, to the branch on origin.

    A branch name would send a commit made after the gate, and a bare id would send a
    tag of that name. An empty or all-zero source would delete the remote branch.

    Returns:
        True when the push succeeded; False after a STOP.
    """
    if _OBJECT_ID_RE.fullmatch(ctx.head) is None:
        detail = "HEAD is not a full commit id; no push ran"
        result.stop("detached-head", common.EXIT_CONFIG, detail)
        return False
    timeout = min(limit, common.remaining_seconds() - PR_RESERVE_SECONDS)
    push = ["push", "origin", f"{ctx.head}^{{commit}}:refs/heads/{ctx.branch}"]
    try:
        group = not common.on_windows()
        done = common.git(push, cwd=ctx.root, timeout=timeout, group=group, printed=printed)
    except (KeyboardInterrupt, SystemExit) as exc:  # run killed it (process group off Windows)
        cause = signals_mod.cancel_cause(exc)
        result.stop("push-interrupted", common.EXIT_EXTERNAL, f"{cause}; {_UNSURE_PUSH_NOTE}")
        return False
    if done.returncode == 0:
        result.add("PUSH", "pushed")
        _after_push(ctx, result)
        return True
    lowered = done.stderr.lower()
    if any(signal in lowered for signal in _REJECTED_SIGNALS):
        result.stop(
            "push-rejected",
            common.EXIT_LOGIC,
            "remote has commits the pushed commit lacks; a force push is a human action",
        )
    elif any(signal in lowered for signal in _PUSH_AUTH_SIGNALS):
        result.stop("auth-failed", common.EXIT_AUTH, "push was not authorized")
    elif done.returncode == common.TIMEOUT_CODE:
        cause = common.cause_line(done.stderr, "push timed out")
        result.stop("push-failed", common.EXIT_EXTERNAL, f"{cause}; {_UNSURE_PUSH_NOTE}")
    else:
        cause = common.cause_line(done.stderr, f"exit {done.returncode}")
        result.stop("push-failed", common.EXIT_EXTERNAL, cause)
    return False


def _after_push(ctx: Context, result: common.Result) -> None:
    """Track the pushed branch and name a commit that stayed local; warn, never stop.

    Git sets no upstream when the push source is a commit id.
    """
    ref = f"refs/heads/{ctx.branch}"
    for key, value in (("remote", "origin"), ("merge", ref)):
        name = f"branch.{ctx.branch}.{key}"
        done = common.git(["config", "--replace-all", name, value], cwd=ctx.root)
        if done.returncode != 0:
            cause = common.cause_line(done.stderr, f"exit {done.returncode}")
            result.add("WARNING", f"pushed, but upstream not set: {name}={value}: {cause}")
            break
    done = common.git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"], cwd=ctx.root)
    tip = done.stdout.strip()
    if tip != ctx.head:
        now = tip[:12] or f"unreadable ({common.cause_line(done.stderr, 'no commit')})"
        detail = f"pushed {ctx.head[:12]}, but local {ctx.branch} is now {now}"
        redo = "review it, then publish again; discharge cannot pass before that"
        result.add("WARNING", f"{detail}; {redo}")


def _review_gate(ctx: Context, args: argparse.Namespace, result: common.Result) -> bool:
    """Refuse a dirty tree or an unreviewed HEAD; return False after a STOP.

    Returns:
        True when the tree is clean and the review gate passes; False after a STOP.
    """
    tree = preflight_mod.check_tree(ctx.root)
    if isinstance(tree, Halt):
        result.stop(tree.reason, tree.code, tree.detail)
        return False
    if tree.failed:
        result.stop("tree-dirty", common.EXIT_LOGIC, tree.detail)
        return False
    reviewed = preflight_mod.check_reviewed(ctx, draft=args.draft, require_axes=args.require_axis)
    if isinstance(reviewed, Halt):
        result.stop(reviewed.reason, reviewed.code, reviewed.detail)
        return False
    result.add("CHECK", f"reviewed={reviewed.state} {reviewed.detail}".rstrip())
    if reviewed.state not in {"PASS", "SKIPPED"}:
        result.stop("head-not-reviewed", common.EXIT_LOGIC, reviewed.detail)
        return False
    return True


def _checked_snapshot(
    ctx: Context, args: argparse.Namespace, body: Path, result: common.Result
) -> Path | None:
    """Snapshot the body once, check the snapshot, and return it; None after a STOP.

    The host gets the snapshot, never the original path, so the bytes that
    passed the checks are the bytes that publish.

    Returns:
        The snapshot path, or None after a STOP.
    """
    text = _read_body(body, result)
    if text is None:
        return None
    snapshot = common.write_private(ctx.root, "pr-body-publish", ".md", text)
    if snapshot is None:
        result.stop("bad-body-file", common.EXIT_CONFIG, "could not write the body snapshot")
        return None
    failed, paths_not_run = split_not_run(run_checks(ctx, args.title, snapshot, result))
    if failed:
        result.stop("check-failed", common.EXIT_LOGIC, ",".join(failed))
        return None
    if paths_not_run and not args.paths_checked_by_hand:
        result.stop(
            "paths-not-checked",
            common.EXIT_LOGIC,
            "compare the body paths to the diff, then pass --paths-checked-by-hand",
        )
        return None
    if paths_not_run:
        result.add("CHECK", "paths=CHECKED-BY-HAND")
    return snapshot


def cmd_publish(args: argparse.Namespace, result: common.Result, _root: Path) -> common.Result:
    push_limit = PUSH_TIMEOUT_SECONDS
    if args.background:
        push_limit = BACKGROUND_PUSH_SECONDS
        common.run_budget.extend(BACKGROUND_PUSH_SECONDS)
    ctx = _detect(args, result)
    if ctx is None:
        return result
    if ctx.mode == "contributor":
        return result.stop(
            "contributor-mode", common.EXIT_LOGIC, "the open PR belongs to another author"
        )
    origin_default = detect_mod.default_branch(ctx.root)
    if ctx.branch in detect_mod.protected_branches(ctx.base, origin_default):
        return result.stop(
            "on-base-branch",
            common.EXIT_LOGIC,
            f"{ctx.branch} is a base branch; create a feature branch",
        )
    body = _body_file(args, result, ctx)
    if body is None or not _review_gate(ctx, args, result):
        return result
    snapshot = _checked_snapshot(ctx, args, body, result)
    if snapshot is None or not _push(ctx, result, push_limit):
        return result
    if ctx.pr is not None:
        result.add("PR", f"host={ctx.host} number={ctx.pr} url={ctx.pr_url or 'unknown'} existing")
        return result.next("discharge")
    return create_mod.create_pr(ctx, args, snapshot, result)


def build_parser() -> common.ResultParser:
    parser = common.ResultParser(prog=SCRIPT, description="Branch, check, push, and open the PR.")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=common.ResultParser)
    branch = sub.add_parser("branch")
    branch.add_argument("--name", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--base", default=None)
    for name in ("check", "publish"):
        command = sub.add_parser(name)
        command.add_argument("--title", required=True)
        command.add_argument("--body-file", required=True)
        command.add_argument("--base", default=None)
        if name == "publish":
            command.add_argument("--draft", action="store_true")
            command.add_argument(
                "--background",
                action="store_true",
                help="Allow the push an hour; needs a background command with a limit above 4140s",
            )
            command.add_argument("--require-axis", action="append", default=[])
            command.add_argument(
                "--paths-checked-by-hand",
                action="store_true",
                help="The model compared the body paths to the diff after paths=NOT-RUN",
            )
    common.add_output_format_arg(parser)
    # A subcommand repeats the flag without a default, so a value given before
    # the subcommand is not overwritten by the subparser's own default.
    for command in (branch, prepare, sub.choices["check"], sub.choices["publish"]):
        command.add_argument(
            "--output-format", choices=common.OUTPUT_FORMATS, default=argparse.SUPPRESS
        )
    return parser


_COMMANDS = {
    "branch": cmd_branch,
    "prepare": cmd_prepare,
    "check": cmd_check,
    "publish": cmd_publish,
}


def run(argv: list[str]) -> tuple[common.Result, str, Path | None]:
    result = common.Result(SCRIPT, REASONS)
    try:
        args = build_parser().parse_args(argv)
    except common.UsageError as exc:
        return result.stop("bad-arguments", common.EXIT_CONFIG, exc), common.peek_format(argv), None
    fmt = common.resolve_format(args.output_format)
    # prepare asks no host, so it keeps the plain-ref rule; the others let detect hold the rest.
    strict = args.command == "prepare"
    if (error := detect_mod.base_arg_error(getattr(args, "base", None), strict=strict)) is not None:
        return result.stop("bad-arguments", common.EXIT_CONFIG, error), fmt, None
    if not all(preflight_mod.AXIS_RE.fullmatch(axis) for axis in getattr(args, "require_axis", [])):
        message = "--require-axis must be a lowercase axis name"
        return result.stop("bad-arguments", common.EXIT_CONFIG, message), fmt, None
    root = common.repo_root()
    if root is None:
        return result.stop("no-repo", common.EXIT_CONFIG, "not inside a git work tree"), fmt, None
    return _COMMANDS[args.command](args, result, root), fmt, root


def main(argv: list[str] | None = None) -> int:
    result, fmt, root = run(argv if argv is not None else sys.argv[1:])
    return common.emit(result, fmt, root)


if __name__ == "__main__":
    raise SystemExit(main())
