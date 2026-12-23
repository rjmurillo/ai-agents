#!/usr/bin/env python3
"""Title, body, and paths-in-diff checks for ship_pr.py (ADR-127).

``ship_pr.py check`` and ``publish`` call ``run_checks``. Each check adds one
``CHECK: <name>=<state>`` line. A check that could not run is reported as
``<name>:not-run`` and is never a pass.

The paths-in-diff check never runs code from the branch being shipped
(owner ruling, 2026-11-25, on security finding 1 of the ship review: the
rejected alternative ran the checkout copy through uv). It reads the
validator and its import closure from the base branch with
``git show origin/<base>:<path>``, writes them to a private temporary tree
(directory 0700, files 0600), and runs that copy under this interpreter with
``-I``. The body file and the branch diff are its data; git reads the diff
from the checkout. ``uv`` is not used, so the branch's lockfile builds nothing.

Accepted trade-off: a PR that changes the validator itself is checked by the
base version until it merges.

When the base has no validator, or the base copy cannot run (exit 2 or a
crash), the check reports ``paths=NOT-RUN``. That is never a pass.

``origin`` is the base's remote unless the open PR belongs to another
repository, as when origin is a fork. Then the remote that names the PR's
repository supplies ``<remote>/<base>``, for the validator and the diff; with no
such remote, or no such ref in it, the check is ``NOT-RUN`` and names
``<owner>/<repo>:<base>``.

vendor-portability: declared. The validator path names the consumer
repository's own ``scripts/validation/pr_description.py`` on its base branch.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict

if TYPE_CHECKING:
    import _ship_common as common
    from ship_detect import Context
else:
    _HERE = Path(__file__).resolve(strict=True).parent  # the real entry, never a symlink's dir
    if "_ship_common" not in sys.modules:  # pragma: no cover - fresh interpreter only
        _s = importlib.util.spec_from_file_location("_ship_common", _HERE / "_ship_common.py")
        _s.loader.exec_module(
            sys.modules.setdefault("_ship_common", importlib.util.module_from_spec(_s))
        )
    common = sys.modules["_ship_common"]

BODY_MARKER = "<!-- replace with PR body -->"
BASE_VALIDATOR = "scripts/validation/pr_description.py"
# The validator imports scripts.github_core from its own tree, so the base
# copy needs the base copy of that package beside it.
BASE_CLOSURE_FILES = ("scripts/__init__.py",)
BASE_CLOSURE_DIRS = ("scripts/github_core",)
VALIDATOR_TIMEOUT_SECONDS = 300
# Run the base validator's file checks with the REST paths CI uses. The
# validator's CLI takes no file list, so call its functions. A base without
# these five names fails the run, and edit_pr_body.py exits 2. A Windows pipe
# defaults to the code page, so the adapter prints UTF-8 as the parent reads it.
EDIT_VALIDATOR = """\
import json
import runpy
import sys

sys.stdout.reconfigure(encoding='utf-8')
validator = runpy.run_path(sys.argv[1])
body, pull, files = json.load(sys.stdin)
paths = validator['_complete_truncated_files'](pull, [{'path': f['filename']} for f in files])
findings = validator['validate_pr_description'](
    [f['path'] for f in paths],
    validator['extract_mentioned_files'](body),
    all_mentioned_files=validator['extract_all_mentioned_files'](body),
)
raise SystemExit(validator['print_results'](findings, ci=True))
"""
# The same rule as validate_pr_description.py's _CONVENTIONAL_COMMIT_PATTERN;
# test_ship_review_findings.py fails if the two drift apart.
_CONVENTIONAL_RE = re.compile(
    r"^(feat|fix|docs|style|refactor|perf|test|chore|ci|build|revert)"
    r"(\(.+\))?!?: .+"
)
# Built with chr() so a formatter cannot turn escapes into the banned bytes.
_DASHES = (chr(0x2013), chr(0x2014))
_TITLE_FORBIDDEN = ('"', "$", "`")


def _validate_description() -> Path:
    return common.skill_script("github", "pr", "validate_pr_description.py")


def title_problem(title: str) -> str | None:
    # The first rule that fails names the problem, so the order is part of the contract.
    checks = (
        (not title.strip() or title != title.strip(), "title is empty or padded"),
        (title.startswith(("@", "-")), "title must not start with @ or -"),
        (any(dash in title for dash in _DASHES), "title has an em or en dash"),
        (
            any(char in title for char in _TITLE_FORBIDDEN),
            "title has a quote, dollar sign, or backtick",
        ),
        (common.CONTROL_RE.search(title) is not None, "title has a control character"),
        (not _CONVENTIONAL_RE.match(title), "title is not a conventional commit"),
    )
    return next((message for failed, message in checks if failed), None)


def body_problem(text: str) -> str | None:
    # The first rule that fails names the problem, so the order is part of the contract.
    # The escaped-newline rule is the same as pr_validations.validate_no_escaped_newlines:
    # a body made of literal backslash-n sequences, with no real line break.
    checks = (
        (BODY_MARKER in text, "body still holds the replace-with-PR-body marker"),
        (any(dash in text for dash in _DASHES), "body has an em or en dash"),
        ("\\n" in text and "\n" not in text.strip(), "body has an escaped newline"),
        (not text.strip(), "body is empty"),
    )
    return next((message for failed, message in checks if failed), None)


def _not_run(result: common.Result, reason: str) -> None:
    result.add("CHECK", f"paths=NOT-RUN {reason}; compare the body to the diff by hand")


def _base_files(root: Path, ref: str) -> list[str] | None:
    """Repository paths to copy from ``ref``, or None when it has no validator.

    Returns:
        The repository paths, or None when ``ref`` has no validator.
    """
    if common.git(["cat-file", "-e", f"{ref}:{BASE_VALIDATOR}"], cwd=root).returncode != 0:
        return None
    files = [BASE_VALIDATOR]
    files += [
        f
        for f in BASE_CLOSURE_FILES
        if common.git(["cat-file", "-e", f"{ref}:{f}"], cwd=root).returncode == 0
    ]
    for directory in BASE_CLOSURE_DIRS:
        listing = common.git(["ls-tree", "-r", "--name-only", ref, "--", directory], cwd=root)
        files += [line for line in listing.stdout.splitlines() if line.endswith(".py")]
    return files


def _write_private_tree(root: Path, ref: str, files: list[str], tree: Path) -> str | None:
    """Copy each base file into ``tree`` with owner-only modes; the failure cause, or None.

    Returns:
        The failure cause, or None when every file was copied.
    """
    for rel in files:
        parts = Path(rel).parts
        if not parts or parts[0] != "scripts" or ".." in parts or Path(rel).is_absolute():
            return f"{rel}: path outside scripts/"
        shown = common.git(["show", f"{ref}:{rel}"], cwd=root)
        if shown.returncode != 0:
            return f"{rel}: " + common.cause_line(shown.stderr, f"git show exit {shown.returncode}")
        target = tree.joinpath(*parts)
        try:
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
            with os.fdopen(os.open(target, flags, 0o600), "w", encoding="utf-8") as handle:
                handle.write(shown.stdout)
        except OSError as exc:
            return f"{rel}: {exc.strerror or exc}"
    return None


def _locate_base(ctx: Context, base: str, result: common.Result) -> tuple[str, str] | None:
    """The remote-tracking ref and display name of the PR's target, or None after a NOT-RUN line.

    Returns:
        The remote-tracking ref and the display name, or None after a NOT-RUN line.
    """
    remote = ctx.base_remote
    target = f"{ctx.base_shown}:{base}" if ctx.base_shown else ""
    if remote is None:
        _not_run(result, f"{target} has no matching git remote; add one and fetch it")
        return None
    # The full remote-tracking name: a tag named <remote>/<base> cannot shadow it.
    ref = f"refs/remotes/{remote}/{base}"
    if common.git(["rev-parse", "--verify", "--quiet", ref], cwd=ctx.root).returncode != 0:
        missing = f"{target} (as {remote}/{base})" if ctx.base_shown else f"origin/{base}"
        _not_run(result, f"{missing} not found; fetch it")
        return None
    return ref, f"{remote}/{base}"


def _check_paths(ctx: Context, body_file: Path, base: str, result: common.Result) -> bool | None:
    """Run the base branch's paths-in-diff validator from a private copy.

    Returns:
        True on a pass, False on a failure, and None when it could not run.
        A None is not a pass: the model must compare the paths by hand.
    """
    located = _locate_base(ctx, base, result)
    if located is None:
        return None
    ref, shown = located
    return _check_paths_at_ref(ctx.root, ref, shown, result, body_file)


def _check_paths_at_ref(
    root: Path,
    ref: str,
    shown: str,
    result: common.Result,
    source: Path | str,
) -> bool | None:
    """Run the ``ref`` validator on a body file, or on an edit's JSON input.

    Returns:
        True on a pass, False on a failure, None when it could not run.
    """
    files = _base_files(root, ref)
    if files is None:
        _not_run(result, f"{shown} has no path validator")
        return None
    try:
        holder = tempfile.TemporaryDirectory(prefix="ship-validator-")
    except OSError as exc:
        _not_run(result, f"could not create a private directory ({exc.strerror or exc})")
        return None
    with holder as directory:
        tree = Path(directory)
        failure = _write_private_tree(root, ref, files, tree)
        if failure:
            _not_run(result, f"could not copy the validator from {shown} ({failure})")
            return None
        validator = str(tree / BASE_VALIDATOR)
        argv = [sys.executable, "-I"]
        edit_input = source if isinstance(source, str) else None
        if edit_input is None:
            argv += [validator, "--body-file", str(source), "--base", ref]
        else:
            argv += ["-c", EDIT_VALIDATOR, validator]
        done = common.run(argv, cwd=root, timeout=VALIDATOR_TIMEOUT_SECONDS, stdin_text=edit_input)
    if done.returncode == 0:
        result.add("CHECK", "paths=PASS")
        return True
    if done.returncode != 1 or "Traceback (most recent call last)" in done.stderr:
        cause = common.cause_line(done.stderr, f"exit {done.returncode}")
        _not_run(result, f"the {shown} validator could not run (exit {done.returncode}): {cause}")
        return None
    result.add("CHECK", f"paths=FAIL exit={done.returncode}")
    for finding in critical_findings(done.stdout)[:10]:
        result.add("FINDING", finding)
    return False


class _PullBase(TypedDict, total=False):
    ref: str
    sha: str


class PullPayload(TypedDict, total=False):
    """The fields of GitHub's pull request payload that the edit check reads."""

    html_url: str
    base: _PullBase


def validate_edit_paths(
    pr: int, payload: PullPayload, body: str, files: list[dict[str, str | int]]
) -> tuple[int, str]:
    """Check a proposed edit using the PR's tracked base and GitHub's file list.

    Returns:
        ``(0, "")`` on a pass, ``(0, notice)`` when the base has no validator,
        ``(1, findings)``, or ``(2, cause)`` when the check cannot run.
    """
    repo_mod = common.load_sibling("_ship_repo")
    root = common.repo_root()
    url = payload.get("html_url") or ""
    target = repo_mod.pr_repo(url, pr)
    if not (root and target):
        return 2, "Cannot run PR description validator without the PR repository checkout"

    remote, _ = repo_mod.base_remote(root, pr, url)
    base = payload.get("base") or {}
    base_ref, base_sha = base.get("ref") or "", base.get("sha") or ""
    if remote is None or not common.safe_ref(base_ref):
        return 2, "Cannot run PR description validator without a matching PR base remote"
    # GitHub's base.sha can trail the branch tip. It must still sit in the
    # fetched base history, so the validator never comes from PR head code.
    ref = f"refs/remotes/{remote}/{base_ref}"
    if (
        not re.fullmatch(r"[0-9a-f]{40}", base_sha)
        or common.git(["merge-base", "--is-ancestor", base_sha, ref], cwd=root).returncode
    ):
        return 2, f"Cannot run PR description validator: fetch {remote}/{base_ref}"
    # Skip only on a listing that worked and is empty: a base without the
    # validator has no CI check to disagree with. A failed lookup is not proof.
    listed = common.git(["ls-tree", "--name-only", base_sha, "--", BASE_VALIDATOR], cwd=root)
    if listed.returncode:
        cause = common.cause_line(listed.stderr, f"exit {listed.returncode}")
        return 2, f"Cannot run PR description validator: git ls-tree failed: {cause}"
    if not listed.stdout.strip():
        return 0, f"Description check skipped: {remote}/{base_ref} has no {BASE_VALIDATOR}"

    result = common.Result("edit_pr_body.py", frozenset())
    passed = _check_paths_at_ref(
        root,
        base_sha,
        f"{remote}/{base_ref}",
        result,
        json.dumps((body, payload, files)),
    )
    if passed is None:
        return 2, "Cannot run PR description validator. " + "\n".join(
            line for kind, line in result.lines if kind == "CHECK"
        )
    if not passed:
        return 1, "PR description check failed.\n" + "\n".join(
            line for kind, line in result.lines if kind == "FINDING"
        )
    return 0, ""


def critical_findings(output: str) -> list[str]:
    """``<issue>: <file>`` for each ``[CRITICAL]`` block the validator printed.

    Returns:
        One ``<issue>: <file>`` string per ``[CRITICAL]`` block, else the bare ``[CRITICAL]`` lines.
    """
    findings: list[str] = []
    issue = None
    for line in output.splitlines():
        stripped = line.strip()
        if stripped.startswith("[CRITICAL]"):
            issue = stripped[len("[CRITICAL]") :].strip() or "critical"
        elif issue and stripped.startswith("File:"):
            findings.append(f"{issue}: {stripped[len('File:') :].strip()}")
            issue = None
    return findings or [
        line for line in output.splitlines() if line.strip().startswith("[CRITICAL]")
    ]


def _check_ado_description(
    ctx: Context, title: str, body_file: Path, result: common.Result
) -> bool:
    """Run the offline Azure DevOps description validator; return False on a failure.

    Returns:
        True when the validator passed; False on a failure.
    """
    helper = _validate_description()
    if not helper.is_file():
        result.add("CHECK", "description=FAIL validate_pr_description.py not found")
        return False
    done = common.run(
        [sys.executable, "-I", str(helper), "--title", title, "--body-file", str(body_file)],
        cwd=ctx.root,
    )
    problem = description_problem(done.returncode, done.stdout, done.stderr)
    if problem:
        result.add("CHECK", f"description=FAIL {problem}")
        return False
    result.add("CHECK", "description=PASS")
    return True


def description_problem(returncode: int, stdout: str, stderr: str = "") -> str | None:
    """Read validate_pr_description.py's JSON report; None when it holds no error.

    Without --fail-on-violation the helper exits 0 even on an error, so the
    report's ErrorCount decides, not the exit code. A nonzero exit carries the
    helper's last stderr line.

    Returns:
        The first failure text, or None when the report holds no error.
    """
    if returncode != 0:
        cause = common.cause_line(stderr, "")
        return f"exit={returncode}" + (f": {cause}" if cause else "")
    start = stdout.find("{")
    report = common.parse_json(stdout[start:]) if start >= 0 else None
    if not isinstance(report, dict) or not isinstance(report.get("ErrorCount"), int):
        return "the validator report did not parse"
    if report["ErrorCount"] == 0:
        return None
    raw_validations = report.get("Validations")
    validations = raw_validations if isinstance(raw_validations, dict) else {}
    for name, item in validations.items():
        if isinstance(item, dict) and item.get("Status") == "FAIL":
            return f"{name}: {item.get('Message', '')}".strip()
    return f"errors={report['ErrorCount']}"


_CMD_TITLE = "title has %, !, a quote, or a trailing backslash, which cmd.exe rewrites for az"
_CMD_PATH = "body file path has %, !, or a quote, which cmd.exe rewrites for az"


def _report(result: common.Result, name: str, problem: str | None) -> bool:
    result.add("CHECK", f"{name}={'FAIL ' + problem if problem else 'PASS'}")
    return problem is None


def run_checks(ctx: Context, title: str, body_file: Path, result: common.Result) -> list[str]:
    """Run every body and title check; add CHECK lines; return failed check names.

    A check that could not run is reported as ``<name>:not-run``.

    Returns:
        The names of the failed checks, then ``<name>:not-run`` for each check that did not run.
    """
    text = body_file.read_text(encoding="utf-8")
    # az is az.cmd on Windows: refuse what cmd.exe would rewrite before any push.
    via_cmd = ctx.host == "ado" and common.on_windows()
    title_issue = title_problem(title)
    if title_issue is None and via_cmd and common.cmd_rewrites(title):
        title_issue = _CMD_TITLE
    body_issue = body_problem(text)
    if body_issue is None and via_cmd and common.cmd_rewrites(f"@{body_file}"):
        body_issue = _CMD_PATH
    outcomes: list[tuple[str, bool | None]] = [
        ("title", _report(result, "title", title_issue)),
        ("body", _report(result, "body", body_issue)),
        ("paths", _check_paths(ctx, body_file, ctx.base, result)),
    ]
    # A title or body that failed its own check never reaches a helper's argv.
    if ctx.host == "ado" and all(ok for _name, ok in outcomes[:2]):
        outcomes.append(("description", _check_ado_description(ctx, title, body_file, result)))
    failed = [name for name, ok in outcomes if ok is False]
    return failed + [f"{name}:not-run" for name, ok in outcomes if ok is None]


def split_not_run(outcome: list[str]) -> tuple[list[str], bool]:
    """Separate real failures from the paths check that could not run.

    Returns:
        The failed check names, and whether any check did not run.
    """
    failed = [name for name in outcome if not name.endswith(":not-run")]
    return failed, len(failed) != len(outcome)
