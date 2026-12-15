#!/usr/bin/env python3
"""Validate that review-axis findings reference files in the PR diff.

After each stage-2 axis returns, the orchestrator passes the axis text to
this script.  The script extracts ``location:`` fields and free-form file
paths, strips line suffixes, and checks each path against the three-dot diff.
Comparison treats ``\\`` and ``/`` as the same separator; reported locations
keep the text the axis wrote.

When one or more locations fall outside the diff, the script exits 1 and
prints the out-of-scope paths to stderr.  With ``--emit-adjusted-text``, it
also prints axis text whose out-of-scope location lines are marked
``[pre-existing - not in this PR diff]`` and whose blocking verdict is
downgraded to WARN when every cited location is outside the PR diff.

When all locations are in scope (or the diff is empty/unavailable), the
script exits 0 and the orchestrator records the axis output unmodified.

With ``--frozen`` (review rounds after the first), a verdict whose every cited
location is outside the PR diff becomes PASS instead of WARN. Those findings
are flagged notes: they stay visible but never count toward the verdict. A
finding tagged ``[diff-caused]`` (a regression the diff causes in a file it did
not touch) or ``[unmet-criterion]`` (an unmet acceptance criterion that points at
a file the PR did not touch) counts, so the output keeps its verdict and the
orchestrator re-derives it from the counted findings.

``--base-branch`` accepts a bare branch name (``main``) or a remote-prefixed
reference (``origin/main``). The script tries ``origin/<base>`` first, then the
value as given, and diffs against the first one that names a commit.

EXIT CODES (ADR-035):
    0 - All locations are in scope, or the diff list is empty or unavailable.
    1 - One or more locations are out of scope.
    2 - No input (no --text and stdin is a terminal), or --base-branch names
        no commit, so the scope check could not run.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Pattern that matches a ``location:`` field in axis output.
# Axis prompts require ``location: file:line`` (or ``file:line-range``).
# The pattern is intentionally broad: it captures the path segment before
# the first colon (file separator) or end-of-value.
# Optional backtick wrapping is handled: ``location: `file:line`` and
# ``**location**: `file:line` `` are both accepted.
_LOCATION_FIELD_RE = re.compile(
    r"(?i)\blocation\b"  # ``location`` word, case-insensitive
    r"\s*\*{0,2}\s*"  # optional closing bold markers: ``**``
    r":\s*"  # colon separator
    r"`?"  # optional opening backtick
    r"([^\s``,\[|\]]+)"  # the path (stops at whitespace/comma/table char/backtick)
)
_PROSE_PATH_RE = re.compile(
    r"(?<![\w./\\-])"
    r"((?:[A-Za-z0-9_.-]+[/\\])*[A-Za-z0-9_.-]+"
    r"\.(?:py|md|yml|yaml|json|ts|js|cs|ps1|sh))"
    r"(?::\d+(?:-\d+)?)?"
    r"(?![\w./\\-])"
)

_VERDICT_RE = re.compile(
    r"(?im)^(?P<prefix>\s*(?:final\s+)?verdict\s*:\s*\[?)"
    r"(?P<token>PASS|WARN|CRITICAL_FAIL|REJECTED|FAIL|NEEDS_REVIEW|"
    r"NON_COMPLIANT|COMPLIANT|PARTIAL|UNKNOWN)"
    r"(?P<suffix>\]?.*)$"
)
_FAIL_VERDICTS = frozenset({"CRITICAL_FAIL", "REJECTED", "FAIL", "NEEDS_REVIEW", "NON_COMPLIANT"})
_COUNTING_VERDICTS = _FAIL_VERDICTS | frozenset({"WARN", "PARTIAL"})
_PRE_EXISTING_MARKER = "[pre-existing - not in this PR diff]"
# An axis tags a finding that counts although its file is outside the diff:
# a regression the diff causes in an untouched file, or an unmet acceptance
# criterion that points at an untouched file.
_COUNTING_TAGS = ("[diff-caused]", "[unmet-criterion]")

# A location value is a file path when it contains a path separator or a
# known extension.  Values like ``line 42`` or ``N/A`` are not file paths.
# For slash-based paths, require at least one segment with more than one
# character to exclude notations like ``N/A``.
_PATH_EXTENSIONS = frozenset(
    {".py", ".md", ".yml", ".yaml", ".json", ".ts", ".js", ".cs", ".ps1", ".sh"}
)


def _looks_like_path(value: str) -> bool:
    """Return True when *value* looks like a file path, not a prose token.

    Rejects single-character-per-segment notations like ``N/A`` or ``x/y``
    (both slash-separated but not file paths), and generic prose tokens
    without any path-like structure.

    Returns:
        True when the value looks like a file path, otherwise False.
    """
    if "/" in value or "\\" in value:
        # Require at least one segment with more than one character so that
        # notations like ``N/A`` (each segment is a single letter) are
        # rejected as prose tokens.
        separator = "/" if "/" in value else "\\"
        segments = value.split(separator)
        if all(len(seg) <= 1 for seg in segments if seg):
            return False
        return True
    dot_pos = value.rfind(".")
    if dot_pos >= 0 and value[dot_pos:].lower() in _PATH_EXTENSIONS:
        return True
    return False


def _strip_line_suffix(location: str) -> str:
    """Strip a ``:line`` or ``:line-range`` suffix from a location value.

    Returns:
        The location with the line suffix removed.
    """
    return re.sub(r":\d+(-\d+)?$", "", location)


# ``git rev-parse --verify --quiet`` exits 1 when a ref is absent. Any other
# nonzero code (128 for "not a git repository") is a git failure, which keeps
# the graceful-degrade path instead of blaming the base argument.
_REV_PARSE_REF_ABSENT = 1


_GIT_TIMEOUT_SECONDS = 30


def _run_git(worktree: str, *args: str) -> subprocess.CompletedProcess[str]:
    """Run ``git -C worktree`` with the given arguments and the shared timeout.

    Returns:
        The completed git process, whatever its exit code.
    """
    return subprocess.run(
        ["git", "-C", worktree, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_GIT_TIMEOUT_SECONDS,
        check=False,
    )


def get_diff_files(worktree: str, base_branch: str) -> list[str] | None:
    """Return the list of files changed in the PR diff.

    *base_branch* may be bare (``main``) or remote-prefixed (``origin/main``).
    It tries ``origin/<base>`` first, then the value as given, and diffs
    against the first that names a commit (issue #7399). A value that is
    empty or starts with ``-`` is never passed to git, which would read it
    as an option.

    A git failure returns *None* so callers can degrade gracefully (exit 0 with
    a warning rather than blocking a review entirely on a git error).

    Returns:
        The list of changed file paths, or None when git is unavailable or fails.

    Raises:
        LookupError: no candidate names a commit. That is a caller error, and
            treating it as an unavailable diff would report a check that never
            ran as passed.
    """
    if not shutil.which("git"):
        return None
    candidates = (
        []
        if not base_branch or base_branch.startswith("-")
        else [f"origin/{base_branch}", base_branch]
    )
    try:
        for base_ref in candidates:
            probe = _run_git(worktree, "rev-parse", "--verify", "--quiet", f"{base_ref}^{{commit}}")
            if probe.returncode == 0:
                break
            if probe.returncode != _REV_PARSE_REF_ABSENT:
                return None
        else:
            tried = ", ".join(candidates) or "(none)"
            message = f"base branch {base_branch!r} did not resolve; tried: {tried}"
            raise LookupError(message)
        result = _run_git(worktree, "diff", "--name-only", f"{base_ref}...HEAD")
        if result.returncode != 0:
            return None
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except (OSError, subprocess.TimeoutExpired):
        return None


def extract_locations(text: str) -> list[str]:
    """Extract file paths from ``location:`` fields and prose in *text*.

    Returns:
        List of path strings: location-field paths first, then prose paths not already listed.
    """
    paths: list[str] = []
    for match in _LOCATION_FIELD_RE.finditer(text):
        raw = match.group(1).strip().strip("`").strip("'\"")
        path = _strip_line_suffix(raw)
        if _looks_like_path(path):
            paths.append(path)
    for match in _PROSE_PATH_RE.finditer(text):
        path = _strip_line_suffix(match.group(1).strip().strip("`").strip("'\""))
        if _looks_like_path(path) and path not in paths:
            paths.append(path)
    return paths


def _normalize_separators(path: str) -> str:
    """Return *path* with ``\\`` separators as ``/``, for comparison only.

    Returns:
        The path with backslash separators replaced by forward slashes.
    """
    return path.replace("\\", "/")


def _file_in_diff(location: str, diff_files: list[str]) -> bool:
    """Return True when *location* matches a file in *diff_files*.

    Supports suffix matching: ``scripts/foo.py`` matches both
    ``scripts/foo.py`` and ``path/to/scripts/foo.py`` in the diff.
    Windows separators match their ``/`` form on either side.

    Returns:
        True when the location equals a diff file or matches it by path suffix, otherwise False.
    """
    normalized_location = _normalize_separators(location)
    for diff_file in diff_files:
        normalized_diff_file = _normalize_separators(diff_file)
        if normalized_diff_file == normalized_location:
            return True
        if normalized_diff_file.endswith(f"/{normalized_location}"):
            return True
        if normalized_location.endswith(f"/{normalized_diff_file}"):
            return True
    return False


def validate_scope(text: str, diff_files: list[str]) -> tuple[list[str], list[str]]:
    """Return (in_scope, out_of_scope) location lists for *text*.

    When *diff_files* is empty the function treats all locations as in-scope.
    This is intentional: an empty diff means either the diff query returned
    no changed files (nothing to scope-check against) or the base branch
    could not be resolved.  In both cases blocking findings would produce
    false positives, so we degrade gracefully.  The caller (``main``) already
    handles ``None`` (git unavailable) separately; an empty list here means
    git succeeded but the three-dot range produced no file names.

    Returns:
        Tuple of the in-scope locations and the out-of-scope locations.
    """
    locations = extract_locations(text)
    if not diff_files:
        return locations, []
    in_scope = [loc for loc in locations if _file_in_diff(loc, diff_files)]
    out_of_scope = [loc for loc in locations if not _file_in_diff(loc, diff_files)]
    return in_scope, out_of_scope


def extract_verdict(text: str) -> str | None:
    """Return the first verdict token in *text*, if present.

    Returns:
        The first verdict token, or None when the text has none.
    """
    match = _VERDICT_RE.search(text)
    return match.group("token") if match else None


def _has_counting_tag(text: str) -> bool:
    return any(tag in text for tag in _COUNTING_TAGS)


def scope_adjusted_verdict(text: str, diff_files: list[str], *, frozen: bool = False) -> str | None:
    """Return the verdict after removing out-of-scope blocking weight.

    If all cited file locations are outside the PR diff, a blocking verdict
    cannot belong to this change. Downgrade it to WARN so the finding stays
    visible without blocking the PR. Mixed in-scope and out-of-scope outputs
    keep their original verdict because at least one cited finding belongs to
    the reviewed diff.

    With *frozen* (review rounds after the first), the same all-out-of-scope
    output becomes PASS for any counting verdict (a blocking verdict, WARN, or
    PARTIAL): the findings are flagged notes and carry no weight. Output that
    carries a counting tag keeps its verdict: such a finding counts although its
    file is outside the diff. The verdict is then file-level, so the caller
    re-derives it from the counted findings.

    Returns:
        The adjusted verdict token, or None when the text has no verdict.
    """
    verdict = extract_verdict(text)
    if verdict is None:
        return None
    in_scope, out_of_scope = validate_scope(text, diff_files)
    if not out_of_scope or in_scope:
        return verdict
    if frozen and _has_counting_tag(text):
        return verdict
    if frozen and verdict in _COUNTING_VERDICTS:
        return "PASS"
    if verdict in _FAIL_VERDICTS:
        return "WARN"
    return verdict


def _replace_verdict(text: str, verdict: str) -> str:
    """Replace the first verdict token in *text* with *verdict*.

    Returns:
        The text with the first verdict token replaced.
    """

    def replace(match: re.Match[str]) -> str:
        return f"{match.group('prefix')}{verdict}{match.group('suffix')}"

    return _VERDICT_RE.sub(replace, text, count=1)


def _annotate_out_of_scope_lines(text: str, out_of_scope: list[str]) -> str:
    if not out_of_scope:
        return text

    out_of_scope_set = set(out_of_scope)
    lines: list[str] = []
    for line in text.splitlines(keepends=True):
        match = _LOCATION_FIELD_RE.search(line)
        location = None
        if match:
            location = _strip_line_suffix(match.group(1).strip().strip("`").strip("'\""))
        else:
            prose_match = _PROSE_PATH_RE.search(line)
            if prose_match:
                location = _strip_line_suffix(prose_match.group(1).strip().strip("`").strip("'\""))
        if location is None:
            lines.append(line)
            continue
        if (
            location in out_of_scope_set
            and _PRE_EXISTING_MARKER not in line
            and not _has_counting_tag(line)
        ):
            newline = "\n" if line.endswith("\n") else ""
            body = line[:-1] if newline else line
            lines.append(f"{body} {_PRE_EXISTING_MARKER}{newline}")
        else:
            lines.append(line)
    return "".join(lines)


def format_scope_checked_text(text: str, diff_files: list[str], *, frozen: bool = False) -> str:
    """Return axis text with out-of-scope findings marked and verdict adjusted.

    Returns:
        The text unchanged when every location is in scope, otherwise the text with out-of-scope
        findings marked and the verdict adjusted.
    """
    _, out_of_scope = validate_scope(text, diff_files)
    if not out_of_scope:
        return text

    adjusted_text = _annotate_out_of_scope_lines(text, out_of_scope)
    original_verdict = extract_verdict(text)
    adjusted_verdict = scope_adjusted_verdict(text, diff_files, frozen=frozen)
    if (
        original_verdict is not None
        and adjusted_verdict is not None
        and adjusted_verdict != original_verdict
    ):
        adjusted_text = _replace_verdict(adjusted_text, adjusted_verdict)
        outcome = (
            "moved to flagged notes (they do not count toward the verdict)"
            if adjusted_verdict == "PASS"
            else f"downgraded to {adjusted_verdict}"
        )
        adjusted_text = (
            adjusted_text.rstrip()
            + "\n\nScope adjustment: original verdict "
            + f"{original_verdict} {outcome} because "
            + "every cited location is outside the PR diff.\n"
        )
    if frozen and _has_counting_tag(text) and adjusted_verdict == original_verdict:
        adjusted_text = (
            adjusted_text.rstrip()
            + "\n\nScope note: tagged findings count, so the verdict is unchanged. "
            + "Re-derive this axis verdict from counted findings only; "
            + "locations marked pre-existing are flagged notes.\n"
        )
    return adjusted_text


_HELP_EPILOG = """\
examples:
  %(prog)s --worktree . --base-branch main
  %(prog)s --worktree . --base-branch origin/main
  %(prog)s --text "src/app.py:42 missing null check"

exit codes:
  0  all locations in scope, or the diff list is empty or unavailable
  1  one or more locations are out of scope
  2  no --text and stdin is a terminal, or --base-branch names no commit
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate review-axis finding locations against the PR diff.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--worktree",
        default=".",
        help="Path to the git worktree to run `git diff` in (default: CWD).",
    )
    parser.add_argument(
        "--base-branch",
        default="main",
        help=(
            "Base branch for the three-dot diff, bare (main) or "
            "remote-prefixed (origin/main) (default: main)."
        ),
    )
    parser.add_argument(
        "--text",
        help="Axis output text to validate.  Reads from stdin when omitted.",
    )
    parser.add_argument(
        "--emit-adjusted-text",
        action="store_true",
        help=(
            "Print axis text with out-of-scope findings marked and any "
            "all-out-of-scope blocking verdict downgraded to WARN."
        ),
    )
    parser.add_argument(
        "--frozen",
        action="store_true",
        help=(
            "Review round 2 or later: a verdict whose every cited location is "
            "outside the PR diff becomes PASS, and those findings are flagged "
            "notes that do not count."
        ),
    )
    args = parser.parse_args(argv)

    if args.text is None and (sys.stdin is None or sys.stdin.isatty()):
        print(
            "validate_findings_scope: no --text given and stdin is a terminal or closed. "
            "Pass --text or pipe the axis output in.",
            file=sys.stderr,
        )
        return 2
    text = args.text if args.text is not None else sys.stdin.read()

    worktree = str(Path(args.worktree).resolve())
    try:
        diff_files = get_diff_files(worktree, args.base_branch)
    except LookupError as exc:
        print(
            f"validate_findings_scope: {exc} in {worktree}; scope check did not run. "
            "Pass a branch name such as main or a ref such as origin/main.",
            file=sys.stderr,
        )
        return 2

    if diff_files is None:
        print(
            f"WARNING: could not get diff for {args.base_branch} (origin-prefixed or as given) "
            f"against HEAD "
            f"in {worktree}; skipping scope check",
            file=sys.stderr,
        )
        if args.emit_adjusted_text:
            print(text, end="" if text.endswith("\n") else "\n")
        return 0

    _, out_of_scope = validate_scope(text, diff_files)
    if args.emit_adjusted_text:
        print(format_scope_checked_text(text, diff_files, frozen=args.frozen), end="")

    if out_of_scope:
        unique_oos = sorted(set(out_of_scope))
        print(
            f"OUT-OF-SCOPE ({len(unique_oos)} location(s) not in PR diff):",
            file=sys.stderr,
        )
        for loc in unique_oos:
            print(f"  {loc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
