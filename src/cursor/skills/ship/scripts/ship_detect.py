#!/usr/bin/env python3
"""Detect the ship context: VCS host, branch, base, HEAD, open PR, and mode.

Phase 1 of the ship driver (ADR-127). Prints result lines and ends on one
``NEXT:`` or ``STOP:`` line.

Result lines: HOST, REMOTE_HOST, BRANCH, BASE, HEAD, PR, PR_URL, PR_AUTHOR,
PR_DRAFT, MODE. ``PR: none`` is printed only after a query that proved no open PR
exists; a failed query is a STOP, never ``PR: none``.

Exit codes (ADR-035): 0 NEXT, 1 logic STOP, 2 config STOP, 3 external STOP,
4 auth STOP.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import _ship_common as common
    import _ship_pr_query as pr_query_mod
    import _ship_repo as repo_mod
    import _ship_windows as windows_mod
else:
    _HERE = Path(__file__).resolve(strict=True).parent  # the real entry, never a symlink's dir
    if "_ship_common" not in sys.modules:  # pragma: no cover - fresh interpreter only
        _s = importlib.util.spec_from_file_location("_ship_common", _HERE / "_ship_common.py")
        _s.loader.exec_module(
            sys.modules.setdefault("_ship_common", importlib.util.module_from_spec(_s))
        )
    common = sys.modules["_ship_common"]
    windows_mod = common.load_sibling("_ship_windows")
    pr_query_mod = common.load_sibling("_ship_pr_query")
    repo_mod = common.load_sibling("_ship_repo")

SCRIPT = "ship_detect.py"
REASONS = frozenset(
    {
        "bad-arguments",
        "no-repo",
        "no-origin",
        "unsupported-remote",
        "detached-head",
        "on-base-branch",
        "pr-query-failed",
        "user-query-failed",
        "auth-failed",
        "pr-author-unknown",
        "unsafe-checkout",
        "base-mismatch",
    }
)
# Phrases a CLI prints for an auth failure. Bare words such as "authentication"
# also appear in echoed branch names and titles, so they are not signals.
_AUTH_SIGNALS = (
    "gh auth login",
    "authentication failed",
    "authentication required",
    "http 401",
    "401 unauthorized",
    "bad credentials",
    "az login",
)
# gh echoes a branch or title in double quotes: that is user data, never a cause.
# Single quotes stay, since az prints its own advice that way (Please run 'az login').
_QUOTED_RE = re.compile(r'"[^"]*"')


@dataclass(frozen=True)
class Context:
    root: Path
    host: str
    remote_host: str
    branch: str
    base: str
    head: str
    pr: int | None
    pr_url: str
    pr_author: str
    mode: str
    pr_draft: bool | None = None
    base_remote: str | None = "origin"
    base_shown: str = ""


@dataclass(frozen=True)
class Halt:
    reason: str
    code: int
    detail: str = ""


def _auth_failure(stderr: str) -> bool:
    lowered = _QUOTED_RE.sub(" ", stderr).lower()
    return any(signal in lowered for signal in _AUTH_SIGNALS)


def query_halt(reason: str, done: common.Completed) -> Halt:
    """A Halt naming the cause: auth signals anywhere in stderr win over the last line.

    Returns:
        A Halt: ``auth-failed`` when stderr holds an auth signal, else ``reason``.
    """
    lines = [line for line in done.stderr.splitlines() if line.strip()]
    auth = [line for line in lines if _auth_failure(line)]
    detail = auth[-1:] or [common.cause_line(done.stderr, f"exit {done.returncode}")]
    if _auth_failure(done.stderr):
        return Halt("auth-failed", common.EXIT_AUTH, detail[0])
    return Halt(reason, common.EXIT_EXTERNAL, detail[0])


def default_branch(root: Path) -> str:
    """The origin default branch: origin/HEAD, else origin/main or origin/master, else main.

    Returns:
        The branch name, without the ``origin/`` prefix.
    """
    done = common.git(["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], cwd=root)
    value = done.stdout.strip()
    if done.returncode == 0 and value.startswith("origin/"):
        candidate = value[len("origin/") :]
        if common.safe_ref(candidate):
            return candidate
    for candidate in ("main", "master"):
        probe = ["rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{candidate}"]
        if common.git(probe, cwd=root).returncode == 0:
            return candidate
    return "main"


# A branch ship never publishes from, whatever --base says.
PROTECTED_BRANCHES = frozenset({"main", "master"})


def protected_branches(base: str, origin_default: str) -> frozenset[str]:
    """The branches no owner run may ship from: main, master, the base, the origin default.

    Returns:
        The set of protected branch names.
    """
    return PROTECTED_BRANCHES | {base, origin_default}


def _github_user(root: Path, host_name: str) -> str | Halt:
    # gh api ignores the origin remote, so name the host: on GitHub Enterprise
    # the login must come from the same host as the PR author.
    done = common.run(["gh", "api", "user", "--jq", ".login", "--hostname", host_name], cwd=root)
    login = done.stdout.strip()
    if done.returncode != 0 or not login:
        return query_halt("user-query-failed", done)
    return login


def _ado_user(root: Path) -> str | Halt:
    done = common.run(
        ["az", "account", "show", "--query", "user.name", "--output", "tsv"], cwd=root
    )
    name = done.stdout.strip()
    if done.returncode != 0 or not name:
        return query_halt("user-query-failed", done)
    return name


def _open_pr(root: Path, host: str, branch: str, base: str | None) -> pr_query_mod.PrQuery | Halt:
    """The open PR's fields, or the Halt for a failed command or a reply that did not parse.

    Returns:
        The PR fields, or a Halt.
    """
    found = (
        pr_query_mod.github_pr(root)
        if host == "github"
        else pr_query_mod.ado_pr(root, branch, base)
    )
    match found:
        case str():
            return Halt("pr-query-failed", common.EXIT_EXTERNAL, found)
        case common.Completed():
            return query_halt("pr-query-failed", found)
        case _:
            return found


def unsafe_checkout(root: Path) -> Halt | None:
    """On Windows, a Halt when ``root`` holds a file CreateProcess would run for git, gh, or az.

    CreateProcess searches the current directory before ``PATH``. Helpers run
    with the checkout root as their directory, and a bare git they spawn
    themselves is searched there first, so a committed ``git.exe`` would run in
    place of git (CWE-427). ``common.run`` resolves its own names on ``PATH``,
    so the check of this process's directory is defense in depth: it holds if a
    helper is ever run without ``cwd``. Elsewhere the check does not apply.

    Returns:
        A Halt naming the planted files, or None.
    """
    if not common.on_windows():
        return None
    places = dict.fromkeys([root.resolve(), Path.cwd().resolve()])
    planted = [
        str(place / name) for place in places for name in windows_mod.planted_programs(place)
    ]
    if not planted:
        return None
    detail = (
        f"{', '.join(planted)} would run instead of the installed program on Windows; "
        "remove or rename it"
    )
    return Halt("unsafe-checkout", common.EXIT_CONFIG, detail)


def _checkout(cwd: Path | None) -> tuple[Path, str, str, str, str] | Halt:
    """Return root, host, remote host, branch, and HEAD of the local checkout.

    Returns:
        The root, host, remote host, branch, and HEAD, or a Halt for an unusable checkout.
    """
    root = common.repo_root(cwd)
    if root is None:
        return Halt("no-repo", common.EXIT_CONFIG, "not inside a git work tree")
    unsafe = unsafe_checkout(root)
    if unsafe is not None:
        return unsafe
    origin = common.git(["remote", "get-url", "origin"], cwd=root)
    if origin.returncode != 0 or not origin.stdout.strip():
        return Halt("no-origin", common.EXIT_CONFIG, "origin remote is not configured")
    host_name = common.remote_host(origin.stdout)
    if host_name is None:
        return Halt(
            "unsupported-remote",
            common.EXIT_CONFIG,
            "origin is not an https, ssh, or scp-style remote",
        )
    branch_done = common.git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=root)
    branch = branch_done.stdout.strip()
    if branch_done.returncode != 0 or branch in {"", "HEAD"}:
        return Halt("detached-head", common.EXIT_CONFIG, "HEAD is not on a branch")
    if not common.safe_ref(branch):
        return Halt("bad-arguments", common.EXIT_CONFIG, "branch name is not a plain ref")
    head = common.git(["rev-parse", "HEAD"], cwd=root).stdout.strip()
    return root, common.classify_host(host_name), host_name, branch, head


def _mode(root: Path, host: str, pr: int | None, author: str, host_name: str) -> str | Halt:
    """Return owner or contributor. An open PR needs a positive identity match.

    Returns:
        ``owner`` or ``contributor``, or a Halt for a PR with no known author or a failed user
        query.
    """
    if pr is None:
        return "owner"
    # A PR whose author the host did not return cannot prove the branch is yours.
    if not author.strip():
        return Halt(
            "pr-author-unknown", common.EXIT_EXTERNAL, f"PR {pr} has no author in the host reply"
        )
    me = _github_user(root, host_name) if host == "github" else _ado_user(root)
    if isinstance(me, Halt):
        return me
    return "owner" if author.strip().lower() == me.strip().lower() else "contributor"


def _pr_base(pr: int, pr_target: str, base: str | None) -> str | Halt:
    """The base of open PR ``pr``: its target branch, which ``--base`` may only repeat.

    The host named the target, so it need only be a branch git accepts, such as
    ``release/2026+hotfix``. It reaches git as one argv element or a
    ``refs/remotes/<remote>/<target>`` path, never as an option or a shell word.

    Returns:
        The base branch, or a Halt for a missing target or a ``--base`` mismatch.
    """
    if not pr_target or not pr_query_mod.valid_branch(pr_target):
        return Halt("pr-query-failed", common.EXIT_EXTERNAL, f"PR {pr} has no target branch")
    if base is not None and base != pr_target:
        detail = f"--base {base} is not the target of open PR {pr}, {pr_target}"
        return Halt("base-mismatch", common.EXIT_CONFIG, detail)
    return pr_target


def base_arg_error(base: str | None, *, strict: bool = False) -> str | None:
    """The message that refuses a typed ``--base``, or None when it may go on. The one home of the rule.

    Two stages. ``strict`` is the plain-ref rule (``common.safe_ref``): it holds when no host
    is asked (``ship_pr.py prepare``) and when no open PR fixes the base, because a new PR
    sends the name to the host and, on Windows, through cmd.exe. Without ``strict`` the
    first stage admits any valid branch (``valid_branch``) too, since an open PR may target
    one such as ``release/2026+hotfix``; ``detect`` then holds it to that PR's own target.

    Returns:
        The refusal message, or None when ``base`` may go on.
    """
    if base is None:
        return None
    if common.safe_ref(base) or (not strict and pr_query_mod.valid_branch(base)):
        return None
    return "--base is not a plain ref"


def _target_branch(
    pr: int | None, pr_target: str, base: str | None, origin_default: str
) -> str | Halt:
    """Pick the branch the diff is against.

    Returns:
        The target of open PR ``pr``; else ``base``, or ``origin_default`` when ``base`` is not
        given. A Halt when the open PR names no usable target, ``--base`` differs from it, or
        ``--base`` is not a plain ref for a new PR.
    """
    if pr is not None:
        # An open PR fixes the base: its diff is against its own target branch.
        return _pr_base(pr, pr_target, base)
    # A new PR sends --base to the host and, on Windows, through cmd.exe: the strict rule.
    error = base_arg_error(base, strict=True)
    if error is not None:
        return Halt("bad-arguments", common.EXIT_CONFIG, error)
    return base or origin_default


def detect(cwd: Path | None = None, base: str | None = None) -> Context | Halt:
    """Return the ship context, or the Halt that stops the run.

    Returns:
        The ``Context``, or the Halt that stops the run.
    """
    checkout = _checkout(cwd)
    if isinstance(checkout, Halt):
        return checkout
    root, host, host_name, branch, head = checkout
    origin_default = default_branch(root)
    pr_query = _open_pr(root, host, branch, base)
    if isinstance(pr_query, Halt):
        return pr_query
    pr, pr_url, author, pr_draft, pr_target = pr_query
    mode = _mode(root, host, pr, author, host_name)
    if isinstance(mode, Halt):
        return mode
    target = _target_branch(pr, pr_target, base, origin_default)
    if isinstance(target, Halt):
        return target
    # The same set publish refuses, so the refusal comes in phase 1.
    if mode == "owner" and pr is None and branch in protected_branches(target, origin_default):
        return Halt("on-base-branch", common.EXIT_LOGIC, f"on {branch}; create a feature branch")
    return Context(
        root,
        host,
        host_name,
        branch,
        target,
        head,
        pr,
        pr_url,
        author,
        mode,
        pr_draft,
        *repo_mod.base_remote(root, pr, pr_url),
    )


def add_context_lines(result: common.Result, ctx: Context, *, pr_key: str = "PR") -> None:
    result.add("HOST", ctx.host)
    result.add("REMOTE_HOST", ctx.remote_host)
    result.add("BRANCH", ctx.branch)
    result.add("BASE", ctx.base)
    result.add("HEAD", ctx.head)
    result.add(pr_key, ctx.pr if ctx.pr is not None else "none")
    if ctx.pr_url:
        result.add("PR_URL", ctx.pr_url)
    if ctx.pr_author:
        result.add("PR_AUTHOR", ctx.pr_author)
    if ctx.pr is not None:
        result.add("PR_DRAFT", str(ctx.pr_draft).lower() if ctx.pr_draft is not None else "unknown")
    result.add("MODE", ctx.mode)


def build_parser() -> common.ResultParser:
    parser = common.ResultParser(prog=SCRIPT, description="Detect the ship context.")
    parser.add_argument("--base", default=None, help="Target branch (default: origin HEAD)")
    common.add_output_format_arg(parser)
    return parser


def run(argv: list[str]) -> tuple[common.Result, str, Path | None]:
    result = common.Result(SCRIPT, REASONS)
    try:
        args = build_parser().parse_args(argv)
    except common.UsageError as exc:
        return result.stop("bad-arguments", common.EXIT_CONFIG, exc), common.peek_format(argv), None
    fmt = common.resolve_format(args.output_format)
    if (error := base_arg_error(args.base)) is not None:
        return result.stop("bad-arguments", common.EXIT_CONFIG, error), fmt, None
    ctx = detect(base=args.base)
    if isinstance(ctx, Halt):
        return result.stop(ctx.reason, ctx.code, ctx.detail), fmt, common.repo_root()
    add_context_lines(result, ctx)
    result.next("validate-only" if ctx.mode == "contributor" else "preflight")
    return result, fmt, ctx.root


def main(argv: list[str] | None = None) -> int:
    result, fmt, root = run(argv if argv is not None else sys.argv[1:])
    return common.emit(result, fmt, root)


if __name__ == "__main__":
    raise SystemExit(main())
