#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Create a new GitHub Issue.

Supports both inline body text and file-based body content.

On success the JSON envelope carries ``Data.number`` (the created issue number
as an int) and ``Data.url`` so ``--output-format json`` callers can capture the
new number programmatically (issue #2767). ``Data.issue_number`` is retained as
an alias for existing callers.

Provenance (issue #5700): ``--source`` is required and records who selected the
work. ``human`` means an explicit human request selected this issue. An owner
login, a human-started session, or a user approving publication is not that.
``agent`` covers everything else and needs Step 0 evidence: ``--blocked-by``
(Q3, who is blocked on what) and ``--signal`` (Q5, the signal that proves it),
or a body that already carries a ``## Step 0`` block with ``### Q3`` and
``### Q5``. Every input check runs before any network call, and one error names
every problem the checks find (issue #7814). The
``source:<value>`` label is created in the target repository when missing and
passed to ``gh issue create`` itself, so an issue never exists without it.
``--source human`` also appends ``<!-- source:human -->`` to the body, the
assertion the repository labeler honors (epic #5698, AC-3). ``--milestone``
(issue #6033) is checked before creation and passed to ``gh issue create``
itself, so an issue never exists without it. When labels fail after creation,
``GITHUB_OUTPUT`` still gets ``success=false``, ``issue_number``, and
``issue_url`` (issue #6180).

Exit codes follow ADR-035:
    0 - Success
    1 - Logic failure after argument parsing
    2 - Usage/configuration error (invalid CLI args, file not found, missing or
        invalid --source, missing or hedged Step 0 evidence, conflicting
        source label; no issue is created)
    3 - External error (API failure, milestone query failure, or the milestone
        does not exist; Error.Type is NotFound for a missing milestone,
        ApiError otherwise; no issue is created. A label failure after
        creation also exits 3 and carries Data.issue_number)
    4 - Auth error (not authenticated)
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    resolve_repo_params,
)
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)
from github_core.validation import (
    escaped_newline_body_error,
    is_allowed_body_file_path,
    is_github_name_valid,
    read_body_file_text,
)


def _load_sibling(filename: str, module_name: str):
    """Load a sibling by path so a same-named module on sys.path cannot replace it."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), filename)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load sibling module: {path}")
    module = importlib.util.module_from_spec(spec)
    # dataclasses in the modules it loads resolve modules through sys.modules.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


provenance = _load_sibling("issue_provenance.py", "_new_issue_provenance")
_milestone = _load_sibling("new_issue_milestone.py", "_new_issue_milestone")
_output = _load_sibling("new_issue_output.py", "_new_issue_output")


# Markers that confirm a real authentication failure in gh stderr. A transient
# REST 5xx (the 503 "Unicorn" page in issue #3139) contains none of these, so
# it classifies as an external ApiError (exit 3), not an AuthError (exit 4).
# Copied verbatim from close_issue.py::_AUTH_ERROR_MARKERS
# (.claude/skills/github/scripts/issue/close_issue.py) to keep gh failure
# classification consistent across the issue scripts.
_AUTH_ERROR_MARKERS = (
    "credential",
    "not logged in",
    "bad credentials",
    "could not authenticate",
    "authentication",
    "requires authentication",
)


def _is_auth_error(message: str) -> bool:
    lowered = message.lower()
    return any(marker in lowered for marker in _AUTH_ERROR_MARKERS)


def _classify_gh_failure(message: str) -> tuple[int, str]:
    """Classify a failed gh operation by its stderr.

    A confirmed auth failure maps to exit 4 / AuthError; every other failure,
    including a transient HTTP 5xx or timeout, maps to exit 3 / ApiError so a
    GitHub outage is not misreported as invalid credentials (issue #3139).
    """
    if _is_auth_error(message):
        return 4, "AuthError"
    return 3, "ApiError"


_HELP_EPILOG = """\
examples:
  %(prog)s --title "Fix login timeout" --source human --body "Steps to reproduce..."
  %(prog)s --title "Add retry to sync" --source agent --body-file issue-body.md --labels enhancement

exit codes:
  0  success
  2  usage/configuration error
  3  external error (API failure, milestone query failure, or milestone not
     found; see Error.Type)
  4  auth error (not authenticated)
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create a new GitHub Issue.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument("--title", required=True, help="Issue title")

    body_group = parser.add_mutually_exclusive_group()
    body_group.add_argument("--body", default="", help="Issue body text")
    body_group.add_argument("--body-file", default="", help="Path to file containing issue body")

    parser.add_argument(
        "--labels",
        default="",
        help='Comma-separated list of labels (e.g., "bug,P1,needs-triage")',
    )
    parser.add_argument(
        "--source",
        required=True,
        choices=provenance.SOURCES,
        help=(
            "Who selected this work. 'human' only for an explicit human request "
            "for this issue; 'agent' for anything an agent chose, even when a "
            "human approved publishing it. Applies the source:<value> label."
        ),
    )
    parser.add_argument(
        "--blocked-by",
        default="",
        help=(
            "Step 0 Q3: who is blocked, and on what. Required with --source agent "
            "unless the body already carries a Step 0 block."
        ),
    )
    parser.add_argument(
        "--signal",
        default="",
        help=(
            "Step 0 Q5: the metric, log, run, or ticket that proves the gap. "
            "Required with --source agent unless the body already carries a "
            "Step 0 block."
        ),
    )
    parser.add_argument(
        "--milestone",
        type=str.strip,
        help=(
            "Milestone title, checked before creation (set_issue_milestone.py lookup) "
            "and passed to the create call."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Validate the request and the milestone, then report the issue that "
            "would be created; create no label, issue, or milestone assignment"
        ),
    )
    add_output_format_arg(parser)
    return parser


class _UsageError(NamedTuple):
    message: str
    error_type: str = "InvalidParams"


def _report_usage_errors(errors: list[_UsageError], fmt: str) -> int:
    """Write one envelope that names every usage error (issue #7814).

    A single error keeps its own message and type. Several errors share one
    line, numbered, with the type InvalidParams.

    Returns:
        The exit code, 2.
    """
    error = errors[0]
    if len(errors) > 1:
        numbered = " ".join(f"[{n}] {e.message}" for n, e in enumerate(errors, start=1))
        error = _UsageError(f"{len(errors)} usage errors: {numbered}")
    write_skill_error(
        error.message,
        2,
        error_type=error.error_type,
        output_format=fmt,
        script_name="new_issue.py",
    )
    return 2


def _read_body(args: argparse.Namespace) -> str | _UsageError:
    if not args.body_file:
        return str(args.body)
    body_path = Path(args.body_file)
    # Containment first, so a path outside every root gets the same answer
    # whether or not it exists (matches close_issue.py and reopen_issue.py).
    if not is_allowed_body_file_path(args.body_file):
        return _UsageError(
            f"Body file must be under the repo root, a temp directory, or the git dir: {args.body_file}"
        )
    if not body_path.exists():
        return _UsageError(f"Body file not found: {args.body_file}", "NotFound")
    try:
        # The strict shared reader (issue #6919). The issue scripts keep the
        # documented linked-worktree git-dir reply flow.
        return read_body_file_text(args.body_file, allow_git_dir=True)
    except (OSError, ValueError) as exc:
        return _UsageError(f"Failed to read body file {args.body_file}: {exc}")


def _validate_request(args: argparse.Namespace, fmt: str) -> tuple[str, str] | int:
    """Run every input check before any network call (issue #5700).

    Returns:
        ``(body, caller_labels)`` with any Step 0 block appended, or an int
        exit code after writing one error envelope for all the errors found.
    """
    errors: list[_UsageError] = []
    if not args.title or not args.title.strip():
        errors.append(_UsageError("Title cannot be empty."))
    if args.milestone is not None and not args.milestone:
        errors.append(_UsageError("Milestone cannot be empty."))
    # _resolve_auth_and_repo refuses these too, but only after this check passes.
    names = ((args.owner, "Owner", "owner"), (args.repo, "Repo", "repository"))
    errors.extend(
        _UsageError(f"Invalid GitHub {label} name: {value}")
        for value, kind, label in names
        if value and not is_github_name_valid(value, kind)
    )

    read = _read_body(args)
    if isinstance(read, _UsageError):
        errors.append(read)
        body, structured_body = "", None
    else:
        # The escaped-newline check runs on the caller's body before the Step 0
        # block is appended; the block's real newlines would otherwise mask it.
        # Such a body has no line structure, so its headings cannot be read.
        body = read
        escape_error = escaped_newline_body_error(body)
        structured_body = None if escape_error else body
        found = (escape_error, provenance.marker_error(args.source, body))
        errors.extend(_UsageError(message) for message in found if message)

    label_error, caller_labels = provenance.split_source_labels(args.labels, args.source)
    if label_error:
        errors.append(_UsageError(label_error))
    evidence_errors, step0_block = provenance.step0_evidence(
        args.source, structured_body, args.blocked_by, args.signal
    )
    errors.extend(_UsageError(message) for message in evidence_errors)
    if errors:
        return _report_usage_errors(errors, fmt)
    if step0_block:
        body = f"{body.rstrip()}\n\n{step0_block}" if body.strip() else step0_block
    return provenance.with_human_marker(args.source, body), caller_labels


def _apply_labels(
    owner: str,
    repo: str,
    issue_number: int,
    url: str,
    labels: str,
    fmt: str,
) -> int | None:
    """Apply labels to an already-created issue.

    Label application runs as a separate ``gh issue edit`` call so a missing
    label does not lose the created issue. On failure, emit the standard error
    envelope carrying the issue number and URL so automation can repair labels
    rather than re-create the issue.

    Returns:
        ``None`` on success (or when no labels were requested), otherwise the
        exit code to return from ``main``.
    """
    if not labels or not labels.strip():
        return None

    label_list = [lbl.strip() for lbl in labels.split(",") if lbl.strip()]
    if not label_list:
        return None

    gh_args = ["gh", "issue", "edit", str(issue_number), "--repo", f"{owner}/{repo}"]
    for lbl in label_list:
        gh_args.extend(["--add-label", lbl])

    try:
        result = subprocess.run(
            gh_args,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        message, kind = (
            ("gh issue edit timed out after 30s", "Timeout")
            if isinstance(exc, subprocess.TimeoutExpired)
            else (f"Could not run gh issue edit: {exc}", "ApiError")
        )
        write_skill_error(
            message,
            3,
            error_type=kind,
            output_format=fmt,
            script_name="new_issue.py",
            extra={"issue_number": issue_number, "url": url},
        )
        return 3

    if result.returncode == 0:
        return None

    error_str = result.stderr.strip() or result.stdout.strip()
    write_skill_error(
        f"Issue #{issue_number} created but label application failed: {error_str}",
        3,
        error_type="ApiError",
        output_format=fmt,
        script_name="new_issue.py",
        extra={"issue_number": issue_number, "url": url},
    )
    return 3


def _resolve_auth_and_repo(
    owner: str,
    repo: str,
    fmt: str,
) -> tuple[str, str] | int:
    """Resolve owner/repo, emitting a JSON envelope on failure.

    No ``gh auth status`` preflight runs here. That preflight blocked working
    GraphQL creates during a transient REST 503 because gh relabels the 503 as
    an invalid token (issue #3139). Authentication is instead classified from
    the actual ``gh issue create`` failure in ``main``.

    Returns:
        ``(owner, repo)`` on success, or an int exit code after writing the
        error envelope so ``main`` can propagate it immediately.
    """
    _stderr_buf = io.StringIO()
    try:
        with contextlib.redirect_stderr(_stderr_buf):
            resolved = resolve_repo_params(owner, repo)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 2
        message = _stderr_buf.getvalue().strip() or "Could not resolve repository parameters."
        write_skill_error(
            message,
            code,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="new_issue.py",
        )
        return code

    return resolved.owner, resolved.repo


_CREATE_TIMEOUT_SECONDS = 30
#: Tolerated clock skew between this host and GitHub, in seconds. An issue
#: created this far before the create started still counts as a possible match.
_CLOCK_SKEW_SECONDS = 5


def _parse_timestamp(timestamp: object) -> datetime | None:
    """Return an ISO 8601 UTC timestamp as an aware datetime, or None when unparseable."""
    if not isinstance(timestamp, str):
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _find_just_created_issue(
    owner: str, repo: str, title: str, started_at: datetime
) -> dict[str, object] | None:
    """Look up an issue the current user may have created with this exact title.

    Read-only and run once after a ``gh issue create`` timeout. GitHub may have
    created the issue before the client gave up, and a caller that retries then
    files a duplicate. Only an issue created at or after ``started_at`` (less the
    clock-skew allowance) can be the one this request made, so an older issue with
    the same title is ignored. A title is not a unique identifier, so a match is a
    possible result, never a proven one. This never retries the create. Any lookup
    failure returns None, so the caller reports the timeout alone.
    """
    # The search text is a hint. The exact title match below decides.
    search = '"' + title.replace('"', " ") + '" in:title'
    try:
        result = subprocess.run(
            [
                "gh",
                "issue",
                "list",
                "--repo",
                f"{owner}/{repo}",
                "--author",
                "@me",
                "--state",
                "all",
                "--search",
                search,
                "--limit",
                "20",
                "--json",
                "number,title,url,createdAt",
            ],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=_CREATE_TIMEOUT_SECONDS,
        )
        if result.returncode != 0:
            return None
        rows = json.loads(result.stdout)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        return None
    if not isinstance(rows, list):
        return None
    earliest = started_at - timedelta(seconds=_CLOCK_SKEW_SECONDS)
    matches: list[tuple[datetime, dict[str, object]]] = []
    for row in rows:
        if not isinstance(row, dict) or row.get("title") != title:
            continue
        created = _parse_timestamp(row.get("createdAt"))
        if created is not None and created >= earliest:
            matches.append((created, row))
    if not matches:
        return None
    _, newest = max(matches, key=lambda pair: pair[0])
    return {"number": newest.get("number"), "url": newest.get("url")}


def _report_create_timeout(
    owner: str, repo: str, title: str, fmt: str, started_at: datetime
) -> int:
    """Write the timeout envelope, naming an issue the timed-out create may have made."""
    existing = _find_just_created_issue(owner, repo, title, started_at)
    message = f"gh issue create timed out after {_CREATE_TIMEOUT_SECONDS}s"
    extra: dict[str, object] | None = None
    if existing is not None:
        message += (
            f". An issue with this exact title was created after the request started: "
            f"#{existing['number']} {existing['url']}. It may be this request's issue. "
            f"Check it before you retry the create."
        )
        extra = {"existing_issue": existing}
    write_skill_error(
        message,
        3,
        error_type="Timeout",
        output_format=fmt,
        script_name="new_issue.py",
        extra=extra,
    )
    return 3


def _create_issue(
    owner: str,
    repo: str,
    title: str,
    body: str,
    source_label: str,
    milestone: str | None,
    fmt: str,
) -> tuple[int, str] | int:
    """Run ``gh issue create`` and return the created issue.

    Classifies the actual operation failure (issue #3139): a missing gh binary
    or a confirmed auth failure maps to exit 4; a 5xx, timeout, or unparseable
    result maps to exit 3.

    The source label and the milestone travel in this call, not in a later
    ``gh issue edit``, so a failure creates no issue instead of an unlabeled or
    unmilestoned one.

    Returns:
        ``(issue_number, url_text)`` on success, or an int exit code after
        writing the error envelope so ``main`` can propagate it immediately.
    """
    gh_args = [
        "gh",
        "issue",
        "create",
        "--repo",
        f"{owner}/{repo}",
        "--title",
        title,
        "--label",
        source_label,
    ]
    if milestone is not None:
        gh_args.extend(["--milestone", milestone])
    if body and body.strip():
        gh_args.extend(["--body", body])

    # Taken immediately before the create so the timeout lookup can tell this
    # request's issue from an older one with the same title.
    started_at = datetime.now(timezone.utc)
    try:
        result = subprocess.run(
            gh_args,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=_CREATE_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return _report_create_timeout(owner, repo, title, fmt, started_at)
    except FileNotFoundError:
        write_skill_error(
            "GitHub CLI (gh) is not installed or not on PATH. Run 'gh auth login' first.",
            4,
            error_type="AuthError",
            output_format=fmt,
            script_name="new_issue.py",
        )
        return 4

    if result.returncode != 0:
        error_str = result.stderr.strip() or result.stdout.strip()
        code, error_type = _classify_gh_failure(error_str)
        write_skill_error(
            f"Failed to create issue: {error_str}",
            code,
            error_type=error_type,
            output_format=fmt,
            script_name="new_issue.py",
        )
        return code

    output_text = result.stdout.strip()
    match = re.search(r"issues/(\d+)", output_text)
    if not match:
        write_skill_error(
            f"Could not parse issue number from result: {output_text}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="new_issue.py",
        )
        return 3

    return int(match.group(1)), output_text


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)

    request = _validate_request(args, fmt)
    if isinstance(request, int):
        return request
    body, caller_labels = request

    auth_result = _resolve_auth_and_repo(args.owner, args.repo, fmt)
    if isinstance(auth_result, int):
        return auth_result
    owner, repo = auth_result
    error: int | None = _milestone.check_milestone(owner, repo, args.milestone, fmt)
    if error is not None:
        return error

    source_label = f"source:{args.source}"
    if args.dry_run:
        write_skill_output(
            {
                "action": "would_create",
                "dryRun": True,
                "owner": owner,
                "repo": repo,
                "title": args.title,
                "source": args.source,
                "labels": [
                    source_label,
                    *(lbl.strip() for lbl in caller_labels.split(",") if lbl.strip()),
                ],
                "milestone": args.milestone,
            },
            output_format=fmt,
            human_summary=f"Dry run: would create issue ({source_label}): {args.title}",
            script_name="new_issue.py",
        )
        return 0

    provenance.ensure_source_label(owner, repo, source_label, args.source)
    create_result = _create_issue(owner, repo, args.title, body, source_label, args.milestone, fmt)
    if isinstance(create_result, int):
        return create_result
    issue_number, output_text = create_result

    # A failure here leaves a created issue, so publish its number first (issue #6180).
    error = _apply_labels(owner, repo, issue_number, output_text, caller_labels, fmt)
    if error is not None:
        _output.write_created_failure(issue_number, output_text)
        return error

    summary = f"Created issue #{issue_number} ({source_label}): {args.title}"
    summary += f" [milestone {args.milestone}]" if args.milestone is not None else ""
    write_skill_output(
        {
            "number": issue_number,
            "issue_number": issue_number,
            "url": output_text,
            "title": args.title,
            "source": args.source,
            "milestone": args.milestone,
        },
        output_format=fmt,
        human_summary=summary,
        script_name="new_issue.py",
    )

    outputs = {"success": "true", "issue_number": str(issue_number), "issue_url": output_text}
    if args.milestone is not None:
        outputs["milestone"] = args.milestone
    _output.write_github_output(outputs)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
