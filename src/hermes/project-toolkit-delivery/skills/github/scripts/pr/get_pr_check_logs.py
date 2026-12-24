#!/usr/bin/env python3
# taste-lint: ignore file-size -- pre-existing debt, unlinted before the ADR-119 source classification
"""Fetch logs from failing GitHub Actions checks on a Pull Request or a run.

Retrieves failure logs from GitHub Actions workflow runs associated with
failing PR checks. Extracts relevant failure snippets with configurable context.

Supports standalone mode (provide --pull-request), pipeline mode (provide
--checks-input with JSON from get_pr_checks.py), and run mode (provide --run-id,
optionally --job-id) for a run with no pull request, such as a red push on main.
Run mode reads the latest attempt unless --attempt or --job-id names an earlier
one. A rerun hides the failed jobs of the attempts before it.

Each result carries ``LogScope``: ``job`` when the text belongs to that job only,
``run`` when only the log of the whole run was readable. A run-scope result for a
known job also carries ``LogScopeReason``, the errors that forced the fallback.
The reason also says when the run attempt is unknown and gh read the latest one.

``gh run view`` starts every line with the job and step name. Each snippet of such
a log names them once, in ``Job`` and ``Step``, and its lines carry neither. The
variables that the runner prints under ``env:`` before a step are left out of every
snippet, and the ``env:`` line gives their count. Line numbers still count the lines of
the log as fetched.

Exit codes follow ADR-035:
    0 - Success (logs retrieved, or no failing checks)
    1 - Invalid parameters
    2 - Config or usage error
    3 - External error (API failure, the PR, run, or job was not found, or no
        log of the run could be read)
    4 - Auth error
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import unicodedata
from typing import TYPE_CHECKING, Any, NamedTuple
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from skill_bootstrap import ensure_plugin_paths

ensure_plugin_paths(__file__, (".claude", "lib"))

from github_core.api import (
    assert_gh_authenticated,
    gh_api_get,
    resolve_repo_params,
)
from github_core.output import (
    add_output_format_arg,
    get_output_format,
    write_skill_error,
    write_skill_output,
)

# ---------------------------------------------------------------------------
# Failure detection patterns
# ---------------------------------------------------------------------------

# Weak signals: single failure words. They also appear inside a step's own
# ``run:`` source echoed at the top of the log, so they yield false positives
# (for example ``echo "::error::..."`` or an action input ``fail-on-cache-miss``).
_WEAK_FAILURE_PATTERNS = [
    r"\berror\b",
    r"\bfail(ed|ure|ing)?\b",
    r"\btraceback\b",
    r"\bexception\b",
    r"\bpanic\b",
    r"\bfatal\b",
    r"\btimeout\b",
    r"ERROR:",
    r"\bsegmentation fault\b",
    r"\bstack trace\b",
    r"\bassertion failed\b",
]

# Authoritative signals: emitted verdicts and exit markers, not quoted source.
# GitHub Actions renders a real ``::error::`` command as ``##[error]`` in the
# downloaded log and ends a failed step with ``Process completed with exit code
# N``; the repo's review axes print a ``Verdict:`` line and an ``Exit Code:``
# line. These outrank the weak words so a tail verdict is never crowded out of
# the bounded snippet by echoed setup source (issue #3113).
_AUTHORITATIVE_PATTERNS = [
    r"##\[error\]",
    r"Process completed with exit code [1-9]",
    r"\bExit Code:\s*[1-9]",
    r"\bVerdict:\s*\w*FAIL",
]

_FAILURE_PATTERNS = _WEAK_FAILURE_PATTERNS + _AUTHORITATIVE_PATTERNS

_COMBINED_PATTERN = re.compile("|".join(_FAILURE_PATTERNS), re.IGNORECASE)
_AUTHORITATIVE_PATTERN = re.compile("|".join(_AUTHORITATIVE_PATTERNS), re.IGNORECASE)

# Fallback list used only when an input check lacks producer-computed
# "IsFailing". Keep aligned with get_pr_checks.py failing CheckRun conclusions,
# plus "ERROR" for StatusContext failures. See #2291.
_FAILING_CONCLUSIONS = (
    "FAILURE",
    "CANCELLED",
    "TIMED_OUT",
    "ACTION_REQUIRED",
    "STALE",
    "STARTUP_FAILURE",
    "ERROR",
)

# Step conclusions that name the step a failed job stopped on. GitHub reports
# them lowercase on the jobs API, unlike the uppercase check conclusions above.
_FAILED_STEP_CONCLUSIONS = ("failure", "cancelled", "timed_out")


_Json = dict[str, Any]


def _is_failing(check: object) -> bool:
    """Return True if a normalized check object represents a failing check.

    Prefer the producer-computed ``IsFailing`` flag from get_pr_checks.py
    (authoritative for both CheckRun and StatusContext, including the ERROR
    state). Fall back to the ``Conclusion`` field only when ``IsFailing`` is
    absent, so callers that pipe minimal check data still work.
    """
    if not isinstance(check, dict):
        raise TypeError("check must be a dict")
    flag = check.get("IsFailing")
    if flag is not None:
        return bool(flag)
    return check.get("Conclusion") in _FAILING_CONCLUSIONS


# ---------------------------------------------------------------------------
# URL parsing helpers
# ---------------------------------------------------------------------------


def get_run_id_from_url(url: str) -> str | None:
    """Extract workflow run ID from a GitHub Actions URL."""
    match = re.search(r"/actions/runs/(\d+)", url)
    return match.group(1) if match else None


def get_job_id_from_url(url: str) -> str | None:
    """Extract job ID from a GitHub Actions URL."""
    match = re.search(r"/job/(\d+)", url)
    return match.group(1) if match else None


def is_github_actions_url(url: str) -> bool:
    """Check if URL points to GitHub Actions on github.com or the ``GH_HOST`` server."""
    enterprise_host = os.environ.get("GH_HOST", "").strip().lower().partition(":")[0]
    parts = urlsplit(url or "")
    return "/actions/runs/" in parts.path and parts.hostname in {"github.com", enterprise_host}


# ---------------------------------------------------------------------------
# Log fetching and parsing
# ---------------------------------------------------------------------------


def _unwrap_checks_payload(checks_data: dict[str, object]) -> dict[str, object] | None:
    """Return the checks payload, or None when the envelope is malformed."""
    if "Data" not in checks_data:
        return checks_data
    payload = checks_data["Data"]
    return payload if isinstance(payload, dict) else None


def _coerce_checks_list(payload: dict[str, object]) -> list[dict[str, Any]] | None:
    """Return a checked list of check objects, or None when malformed."""
    checks_value = payload.get("Checks")
    if checks_value is None:
        return []
    if not isinstance(checks_value, list):
        return None
    if not all(isinstance(check, dict) for check in checks_value):
        return None
    return checks_value


def _merge_ref_unusable(payload: dict[str, object]) -> bool:
    """Return True when get_pr_checks reports an unusable merge ref."""
    return payload.get("MergeRefUsable") is False


def _write_merge_ref_warning(payload: dict[str, object], fmt: str) -> None:
    """Emit a non-fatal warning when the merge ref is unusable.

    Unlike the original hard-exit version, this prints a human-readable
    warning and returns so the caller can still fetch logs for any checks
    that have a known DetailsUrl (issue #3911).
    """
    warning = payload.get("MergeStateWarning")
    message = (
        warning
        if isinstance(warning, str) and warning
        else "PR merge ref cannot be built; check logs are incomplete"
    )
    print(f"[WARNING] {message}", file=sys.stderr)


def _write_merge_ref_error(payload: dict[str, object], fmt: str) -> None:
    warning = payload.get("MergeStateWarning")
    message = (
        warning
        if isinstance(warning, str) and warning
        else "PR merge ref cannot be built; check logs are incomplete"
    )
    write_skill_error(
        message,
        1,
        error_type="VerificationFailed",
        output_format=fmt,
        script_name="get_pr_check_logs.py",
    )


def _check_name(check: dict[str, Any]) -> str:
    return str(check.get("Name") or "")


def _select_named_checks(
    checks_list: list[dict[str, Any]],
    names: list[str],
    fmt: str,
) -> list[dict[str, Any]] | None:
    """Keep checks whose name matches one of ``names`` (case-insensitive).

    Returns the list unchanged when no name is given. Returns None after
    writing an error when a requested name matches no check, so a typo never
    reads as "no failing checks".
    """
    if not names:
        return checks_list
    present = {_check_name(c).casefold() for c in checks_list}
    missing = [n for n in names if n.casefold() not in present]
    if missing:
        available = sorted({_check_name(c) for c in checks_list})
        write_skill_error(
            f"No check named {missing}; available checks: {available}",
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None
    wanted = {n.casefold() for n in names}
    return [c for c in checks_list if _check_name(c).casefold() in wanted]


def _failing_checks_from_payload(
    payload: dict[str, object],
    fmt: str,
    check_names: list[str] | None = None,
) -> tuple[list[dict[str, Any]] | None, bool, str | None, int]:
    """Return failing checks, merge-ref state, warning text, and exit code.

    ``check_names`` narrows the checks considered to those with a matching name.
    """
    merge_ref_unusable = _merge_ref_unusable(payload)
    if merge_ref_unusable:
        _write_merge_ref_warning(payload, fmt)

    checks_list = _coerce_checks_list(payload)
    if checks_list is None:
        if merge_ref_unusable:
            _write_merge_ref_error(payload, fmt)
            return None, merge_ref_unusable, None, 1
        write_skill_error(
            "Checks response contains malformed Checks payload",
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, merge_ref_unusable, None, 1

    selected = _select_named_checks(checks_list, check_names or [], fmt)
    if selected is None:
        return None, merge_ref_unusable, None, 1

    failing_checks = [c for c in selected if _is_failing(c)]
    if not merge_ref_unusable:
        return failing_checks, merge_ref_unusable, None, 0

    if not any(c.get("DetailsUrl") for c in failing_checks):
        _write_merge_ref_error(payload, fmt)
        return None, merge_ref_unusable, None, 1

    merge_ref_warning = (
        str(payload.get("MergeStateWarning") or "")
        or "PR merge ref unusable; logs may be incomplete"
    )
    return failing_checks, merge_ref_unusable, merge_ref_warning, 0


class _Origin(NamedTuple):
    """Where a searched line came from in the fetched log."""

    number: int
    job: str = ""
    step: str = ""

    @property
    def section(self) -> tuple[str, str]:
        """Name the step that printed the line.

        Returns:
            The job and the step.
        """
        return self.job, self.step


_GH_PREFIX = re.compile(r"([^\t]*)\t([^\t]*)\t")


def _split_gh_prefix(content: str) -> Iterator[tuple[str, _Origin]]:
    """Move the ``<job>\\t<step>\\t`` prefix of each ``gh run view`` line into its origin.

    gh writes one prefix per newline. ``str.splitlines`` also breaks on other
    characters, such as a form feed, so a piece after one of those has no prefix.
    It belongs to the step of the line before it, and its tabs are log text.

    Yields:
        Each line without the prefix, and its origin.
    """
    job = step = ""
    at_line_start = True
    for number, raw in enumerate(content.splitlines(keepends=True), start=1):
        text = raw.splitlines()[0]
        prefix = _GH_PREFIX.match(text) if at_line_start else None
        if prefix:
            job, step = prefix.groups()
            text = text[prefix.end() :]
        yield text, _Origin(number, job, step)
        at_line_start = raw.endswith("\n")


# The runner opens a step with a ``Run`` group: the command, its shell or inputs,
# then the environment. Every variable is ``  NAME: value``, and the later lines of
# a multi-line value have no timestamp. A step's first line may start with a byte
# order mark.
_TIMESTAMP = r"\d{4}-\d\d-\d\dT[\d:.]+Z "
_LINE_START = rf"^\ufeff?(?:{_TIMESTAMP})?"
_GROUP_START = re.compile(_LINE_START + r"##\[group\]")
_RUN_GROUP_START = re.compile(_LINE_START + r"##\[group\]Run ")
_GROUP_END = re.compile(_LINE_START + r"##\[endgroup\]")
_ENV_LINE = re.compile(rf"^\ufeff?{_TIMESTAMP}env:\s*$")
_NOT_A_VARIABLE = re.compile(rf"^\ufeff?{_TIMESTAMP}(?!  [^\s:]+:(?: |$))")


def _env_dumps(log_lines: list[str]) -> dict[int, int]:
    """Find the ``env:`` dump at the end of each ``Run`` group.

    A line of another shape after ``env:`` shows that the text is not a dump: it
    is an echoed command, or the output of a tool that opened its own ``Run`` group
    and may hold the failure. An ``env:`` line with no timestamp is part of a value. A group with no end marker gives nothing, because its
    extent is unknown.

    Returns:
        The index of each ``env:`` line, mapped to that of its ``##[endgroup]``.
    """
    dumps: dict[int, int] = {}
    in_run_group = False
    env_start: int | None = None
    for i, line in enumerate(log_lines):
        if _GROUP_START.match(line):
            in_run_group = bool(_RUN_GROUP_START.match(line))
            env_start = None
        elif not in_run_group:
            continue
        elif _GROUP_END.match(line):
            if env_start is not None:
                dumps[env_start] = i
            in_run_group = False
        elif _ENV_LINE.match(line):
            env_start = i
        elif _NOT_A_VARIABLE.match(line):
            env_start = None
    return dumps


def _searchable_lines(content: str, source: str) -> tuple[list[str], list[_Origin]]:
    """Return the log lines worth searching, and the origin of each.

    Only the ``job`` source is free of the gh prefix, and a tab in it is log text.
    The variables under ``env:`` go before the search, so ``OVERALL_STATUS: FAIL``
    is no match and the dump uses one line of ``max_lines``, which gives the count.

    Returns:
        The kept lines and their origins, in log order.
    """
    if source == "job":
        numbered = [(text, _Origin(n)) for n, text in enumerate(content.splitlines(), start=1)]
    else:
        numbered = list(_split_gh_prefix(content))
    lines = [text for text, _ in numbered]
    dumps = _env_dumps(lines)
    left_out = {i for start, end in dumps.items() for i in range(start + 1, end)}
    kept = [i for i in range(len(lines)) if i not in left_out]
    texts = [
        f"{lines[i]} [{dumps[i] - i - 1} lines left out]" if i in dumps else lines[i] for i in kept
    ]
    return texts, [numbered[i][1] for i in kept]


def _rank_matches(log_lines: list[str]) -> list[int]:
    """Return failure-matching line indices, most authoritative first.

    Authoritative markers rank before weak word matches; within a tier the
    later line wins, so a tail verdict beats echoed setup source (#3113).
    """
    matches = [i for i, line in enumerate(log_lines) if _COMBINED_PATTERN.search(line)]
    return sorted(
        matches,
        key=lambda i: (0 if _AUTHORITATIVE_PATTERN.search(log_lines[i]) else 1, -i),
    )


def _step_window(match: int, origins: Sequence[_Origin], context_lines: int) -> range:
    """Find the lines around a match, up to the first line of another step.

    Returns:
        The line indices.
    """
    section = origins[match].section
    start = end = match
    while start > max(0, match - context_lines) and origins[start - 1].section == section:
        start -= 1
    last = min(len(origins) - 1, match + context_lines)
    while end < last and origins[end + 1].section == section:
        end += 1
    return range(start, end + 1)


def _claim_lines(
    ranked: list[int],
    origins: Sequence[_Origin],
    context_lines: int,
    max_lines: int,
) -> set[int]:
    """Claim context windows around ranked matches until the budget fills.

    A window stops at the step of its match. The next step may be another job's.
    """
    claimed: set[int] = set()
    for i in ranked:
        if len(claimed) >= max_lines:
            break
        if i in claimed:
            continue
        fresh = [n for n in _step_window(i, origins, context_lines) if n not in claimed]
        remaining = max_lines - len(claimed)
        claimed.update(fresh[:remaining])
    return claimed


def _group_runs(sorted_lines: list[int], origins: Sequence[_Origin]) -> list[tuple[int, int]]:
    """Collapse a sorted line-index list into contiguous (start, end) runs of one step."""
    runs: list[tuple[int, int]] = []
    start = prev = sorted_lines[0]
    for n in sorted_lines[1:]:
        if n == prev + 1 and origins[n].section == origins[prev].section:
            prev = n
            continue
        runs.append((start, prev))
        start = prev = n
    runs.append((start, prev))
    return runs


def _run_has_authoritative(run: tuple[int, int], log_lines: list[str]) -> bool:
    start, end = run
    return any(_AUTHORITATIVE_PATTERN.search(log_lines[n]) for n in range(start, end + 1))


def _run_to_snippet(
    start: int,
    end: int,
    log_lines: list[str],
    origins: Sequence[_Origin],
) -> dict[str, object]:
    """Build a snippet dict for a claimed run, keyed on its best match line."""
    matches = [n for n in range(start, end + 1) if _COMBINED_PATTERN.search(log_lines[n])]
    authoritative = [n for n in matches if _AUTHORITATIVE_PATTERN.search(log_lines[n])]
    rep = authoritative[0] if authoritative else (matches[0] if matches else start)
    job, step = origins[rep].section
    names = {"Job": job, "Step": step} if job or step else {}
    return {
        **names,
        "LineNumber": origins[rep].number,
        "MatchedLine": log_lines[rep].strip(),
        "Context": "\n".join(log_lines[start : end + 1]),
        "StartLine": origins[start].number,
        "EndLine": origins[end].number,
    }


def get_failure_snippets(
    log_lines: list[str],
    context_lines: int,
    max_lines: int,
    origins: Sequence[_Origin] = (),
) -> list[dict[str, object]]:
    """Extract failure snippets, prioritizing authoritative verdicts.

    GitHub Actions echoes a step's own ``run:`` source at the top of the log.
    Weak word matches inside that echoed source used to consume the whole
    ``max_lines`` budget before the scan reached the real verdict near the tail
    (issue #3113). Matches are now ranked (authoritative markers first, then
    later-in-log before earlier), claimed within budget, and overlapping
    windows merged, so the authoritative failure always lands in the snippet.
    Authoritative snippets are returned before weak ones.

    ``origins`` gives the log line number, job, and step of each line. Without
    it the lines are numbered from 1 and belong to one unnamed step.
    """
    origins = origins or [_Origin(number) for number in range(1, len(log_lines) + 1)]
    ranked = _rank_matches(log_lines)
    claimed = _claim_lines(ranked, origins, context_lines, max_lines)
    if not claimed:
        return []
    runs = _group_runs(sorted(claimed), origins)
    runs.sort(key=lambda r: (0 if _run_has_authoritative(r, log_lines) else 1, r[0]))
    return [_run_to_snippet(start, end, log_lines, origins) for start, end in runs]


# Terminal escape sequences: CSI (colour), OSC (titles, links), then two-byte.
_ANSI_ESCAPE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(?:\x07|\x1b\\)|[@-Z\\^_])")

# Job logs carry colour codes, and current gh refuses to print those without
# this flag (issue #7834). Older gh has no such flag and prints them.
_ALLOW_ESCAPES = "--allow-escape-sequences"

# gh can exit 0 and print this when the redirect to log storage fails. The text
# is a transport error, not a log, so it must not be searched for failures.
_BLOB_ERROR_PREFIX = "error connecting to "


def _log_problem(result: subprocess.CompletedProcess[str]) -> str:
    """Say why a finished gh log command gave no usable log.

    Returns:
        The reason, or an empty string when the output is a log.
    """
    if result.returncode != 0:
        return result.stderr.strip() or f"gh exited {result.returncode}"
    if not result.stdout:
        return "gh returned an empty log"
    if result.stdout.startswith(_BLOB_ERROR_PREFIX):
        return result.stdout.splitlines()[0]
    return ""


def _read_gh_log(cmd: list[str], timeout: int) -> str:
    """Run one gh log command and strip terminal escapes from its output.

    Returns:
        The log text.

    Raises:
        RuntimeError: The command failed or printed no log; the message says why.
    """
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        raise RuntimeError(str(exc)) from exc
    problem = _log_problem(result)
    if "unknown flag" in problem and _ALLOW_ESCAPES in cmd:
        return _read_gh_log([arg for arg in cmd if arg != _ALLOW_ESCAPES], timeout)
    if problem:
        raise RuntimeError(problem)
    return _ANSI_ESCAPE.sub("", result.stdout)


def fetch_workflow_run_logs(
    owner: str,
    repo: str,
    run_id: str,
    job_id: str | None,
    attempt: int | None = None,
) -> dict[str, object]:
    """Fetch logs for a GitHub Actions workflow run, narrowest scope first.

    ``attempt`` pins every ``gh run view`` read. Without it gh reads the latest
    attempt, which is the wrong log for a job of an earlier one.

    Returns:
        ``Content`` with its ``Source`` and ``Scope`` (what the text covers), or
        ``Error``. ``ScopeReason`` is set when a job was asked for and the text
        is the log of the whole run, or of an attempt that could not be pinned.
    """
    slug = f"{owner}/{repo}"
    view = ["gh", "run", "view", "--repo", slug]
    if attempt:
        view += ["--attempt", str(attempt)]
    run = [*view, run_id]
    reads = [
        ("run-failed", "run", [*run, "--log-failed"], 60),
        ("run-full", "run", [*run, "--log"], 120),
    ]
    if job_id:
        endpoint = f"repos/{slug}/actions/jobs/{job_id}/logs"
        reads = [
            ("job", "job", ["gh", "api", endpoint, _ALLOW_ESCAPES], 60),
            ("job-failed", "job", [*view, "--job", job_id, "--log-failed"], 60),
            *reads,
        ]

    errors: list[str] = []
    for source, scope, cmd, timeout in reads:
        try:
            content = _read_gh_log(cmd, timeout)
        except RuntimeError as exc:
            errors.append(f"{source}: {exc}")
            continue
        found = {"Success": True, "Content": content, "Source": source, "Scope": scope}
        if job_id and source != "job" and not attempt:
            errors.append("run attempt unknown, so this is the latest attempt")
            found["ScopeReason"] = "; ".join(errors)
        if job_id and scope == "run":
            found["ScopeReason"] = "; ".join(errors)
        return found

    return {
        "Success": False,
        "Error": f"Failed to fetch logs: {'; '.join(errors)}",
        "Source": "none",
    }


def get_failed_steps(owner: str, repo: str, job_id: str) -> _Json:
    """Return the failed step names and the run attempt of one Actions job.

    An aggregate job such as "Enforce Blocking Issues" fails on a single step.
    Naming that step tells the reader where to look without reading the log.
    A lookup failure is reported in ``Error``; it never aborts log retrieval.
    """
    try:
        result = subprocess.run(
            ["gh", "api", f"repos/{owner}/{repo}/actions/jobs/{job_id}"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return {"Steps": [], "Error": f"Failed to fetch job steps: {exc}"}
    if result.returncode != 0:
        return {"Steps": [], "Error": f"Failed to fetch job steps: {result.stderr.strip()}"}
    try:
        job = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        return {"Steps": [], "Error": f"Failed to parse job steps: {exc}"}
    fields = job if isinstance(job, dict) else {}
    found: _Json = {"Steps": []}
    if fields.get("run_attempt"):
        found["RunAttempt"] = fields["run_attempt"]
    steps = fields.get("steps")
    if not isinstance(steps, list):
        return {**found, "Error": "Job payload has no steps list"}
    found["Steps"] = [
        {"Number": s.get("number"), "Name": s.get("name", ""), "Conclusion": s.get("conclusion")}
        for s in steps
        if isinstance(s, dict) and s.get("conclusion") in _FAILED_STEP_CONCLUSIONS
    ]
    return found


def _attach_failed_steps(
    check_result: dict[str, object],
    owner: str,
    repo: str,
    job_id: str,
) -> int | None:
    """Record the failed step names (and any lookup error) on a check result.

    Returns:
        The run attempt the job belongs to, or None when it is unknown.
    """
    steps = get_failed_steps(owner, repo, job_id)
    check_result["FailedSteps"] = steps["Steps"]
    if "Error" in steps:
        check_result["FailedStepsError"] = steps["Error"]
    return steps.get("RunAttempt")


def _attach_tail(
    check_result: _Json, log_lines: list[str], origins: Sequence[_Origin], tail_lines: int
) -> None:
    """Record the last lines of the log on a check result.

    A whole-run log is cut to the lines of the job first, because it ends with its
    last job, which need not be the one asked for. A check without a job
    ID may not be a job; when the log has no line of it, it keeps the run's tail.
    """
    if check_result["LogScope"] == "run":
        name = check_result["Name"]
        job_lines = [
            line for line, origin in zip(log_lines, origins, strict=True) if origin.job == name
        ]
        if "JobId" in check_result and not job_lines:
            check_result["LogScopeReason"] = (
                f"{check_result['LogScopeReason']}; "
                f"the {check_result['LogSource']} log has no line of this job"
            )
        if "JobId" in check_result or job_lines:
            log_lines = job_lines
    check_result["Tail"] = "\n".join(log_lines[-tail_lines:])


class LogExcerpt(NamedTuple):
    """How much of each log to return. ``tail_lines`` of 0 returns no ``Tail``."""

    max_lines: int
    context_lines: int
    tail_lines: int = 0


def get_check_logs(
    owner: str,
    repo: str,
    failing_checks: list[dict[str, Any]],
    excerpt: LogExcerpt,
) -> list[dict[str, object]]:
    """Fetch logs for all failing checks."""
    results: list[dict[str, object]] = []

    for check in failing_checks:
        check_result: dict[str, object] = {
            "Name": check.get("Name", ""),
            "DetailsUrl": check.get("DetailsUrl", ""),
            "State": check.get("State", ""),
            "Conclusion": check.get("Conclusion", ""),
        }

        details_url = check.get("DetailsUrl", "")

        if not is_github_actions_url(details_url):
            check_result["LogSource"] = "external"
            check_result["Note"] = "External CI system, logs not accessible via GitHub API"
            check_result["Snippets"] = []
            results.append(check_result)
            continue

        run_id = get_run_id_from_url(details_url)
        job_id = get_job_id_from_url(details_url)

        if not run_id:
            check_result["LogSource"] = "error"
            check_result["Error"] = "Could not extract run ID from URL"
            check_result["Snippets"] = []
            results.append(check_result)
            continue

        check_result["RunId"] = run_id
        attempt = check.get("RunAttempt")
        if job_id:
            check_result["JobId"] = job_id
            attempt = _attach_failed_steps(check_result, owner, repo, job_id) or attempt

        log_result = fetch_workflow_run_logs(owner, repo, run_id, job_id, attempt)

        if not log_result["Success"]:
            check_result["LogSource"] = "error"
            check_result["Error"] = log_result.get("Error", "Unknown error")
            check_result["Snippets"] = []
            results.append(check_result)
            continue

        check_result["LogSource"] = log_result["Source"]
        check_result["LogScope"] = log_result["Scope"]
        scope_reason = log_result.get("ScopeReason")
        if scope_reason:
            check_result["LogScopeReason"] = scope_reason

        content = log_result["Content"]
        text = content if isinstance(content, str) else ""
        log_lines, origins = _searchable_lines(text, str(log_result["Source"]))

        snippets = get_failure_snippets(
            log_lines, excerpt.context_lines, excerpt.max_lines, origins
        )
        check_result["Snippets"] = snippets
        check_result["TotalLogLines"] = len(text.splitlines())
        if excerpt.tail_lines:
            _attach_tail(check_result, log_lines, origins, excerpt.tail_lines)

        results.append(check_result)

    return results


def _payload_from_checks_input(
    checks_input: str,
    pr_number: int,
    fmt: str,
) -> tuple[dict[str, object] | None, int, int]:
    """Parse pipeline input into a normalized checks payload."""
    try:
        checks_data = json.loads(checks_input)
    except json.JSONDecodeError as exc:
        write_skill_error(
            f"Failed to parse checks input: {exc}",
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, pr_number, 1

    if not checks_data.get("Success"):
        write_skill_error(
            f"Input checks data indicates failure: {checks_data.get('Error', '')}",
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, pr_number, 1

    payload = _unwrap_checks_payload(checks_data)
    if payload is None:
        write_skill_error(
            "Checks response contains malformed Data payload",
            1,
            error_type="InvalidParams",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, pr_number, 1

    payload_number = payload.get("Number")
    if isinstance(payload_number, int) and pr_number == 0:
        pr_number = payload_number
    elif isinstance(payload_number, str) and payload_number.isdigit() and pr_number == 0:
        pr_number = int(payload_number)
    return payload, pr_number, 0


def _payload_from_pull_request(
    owner: str,
    repo: str,
    pr_number: int,
    fmt: str,
) -> tuple[dict[str, object] | None, int]:
    """Fetch checks for standalone mode and return a normalized payload."""
    checks_script = os.path.join(os.path.dirname(__file__), "get_pr_checks.py")
    result = subprocess.run(
        [
            sys.executable,
            checks_script,
            "--owner",
            owner,
            "--repo",
            repo,
            "--pull-request",
            str(pr_number),
            "--output-format",
            "json",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )

    if result.returncode in (2, 3, 7):
        print(result.stdout)
        return None, result.returncode

    try:
        checks_data = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        write_skill_error(
            f"Failed to parse checks response: {exc}",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, 3

    if not checks_data.get("Success"):
        print(result.stdout)
        return None, 2

    payload = _unwrap_checks_payload(checks_data)
    if payload is None:
        write_skill_error(
            "Checks response contains malformed Data payload",
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return None, 3
    return payload, 0


_JOBS_PER_PAGE = 100


class _SourceError(Exception):
    """The flags name no readable log source. Carries the ADR-035 exit code."""

    def __init__(self, message: str, code: int, error_type: str) -> None:
        super().__init__(message)
        self.code = code
        self.error_type = error_type


def _get_object(endpoint: str, what: str) -> _Json:
    """Read one REST object.

    Returns:
        The decoded object.

    Raises:
        _SourceError: The read failed, or ``what`` does not exist.
    """
    payload, error = gh_api_get(endpoint)
    if isinstance(payload, dict):
        return payload
    message = f"{what} read failed: {error or 'response is not an object'}"
    error_type = "ApiError"
    if "HTTP 404" in error or "Not Found" in error:
        message = f"{what} not found"
        error_type = "NotFound"
    raise _SourceError(message, 3, error_type)


def _run_name(run_id: int, attempt: int | None) -> str:
    """Name a run, or one attempt of it, for a message.

    Returns:
        A phrase that starts in lower case.
    """
    return f"attempt {attempt} of run {run_id}" if attempt else f"run {run_id}"


def _run_endpoint(base: str, run_id: int, attempt: int | None) -> str:
    """Build the endpoint of one run attempt.

    Returns:
        The path. Without ``attempt`` it answers for the latest attempt.
    """
    endpoint = f"{base}/runs/{run_id}"
    return f"{endpoint}/attempts/{attempt}" if attempt else endpoint


def _read_run_jobs(base: str, run_id: int, attempt: int | None) -> list[_Json]:
    """Read every job of a run attempt, across all pages.

    Returns:
        The job objects.

    Raises:
        _SourceError: A page could not be read, so the list is incomplete.
    """
    endpoint = _run_endpoint(base, run_id, attempt)
    what = f"Jobs of {_run_name(run_id, attempt)}"
    jobs: list[_Json] = []
    page = 1
    while True:
        query = f"per_page={_JOBS_PER_PAGE}&page={page}"
        listing = _get_object(f"{endpoint}/jobs?{query}", what)
        if "jobs" not in listing:
            message = f"{what} read failed: response has no jobs list"
            raise _SourceError(message, 3, "ApiError")
        batch = listing["jobs"]
        jobs.extend(batch)
        if len(batch) < _JOBS_PER_PAGE:
            return jobs
        page += 1


def _job_to_check(job: _Json) -> _Json:
    """Map an Actions job to the check shape that get_pr_checks.py emits.

    Returns:
        The check object.
    """
    conclusion = str(job.get("conclusion") or "").upper()
    return {
        "Name": job.get("name") or "",
        "State": str(job.get("status") or "").upper(),
        "Conclusion": conclusion,
        "IsFailing": conclusion in _FAILING_CONCLUSIONS,
        "DetailsUrl": job.get("html_url") or "",
        "RunAttempt": job.get("run_attempt"),
    }


def _payload_from_run(
    owner: str, repo: str, run_id: int, job_id: int, attempt: int | None = None
) -> _Json:
    """Read a run's jobs, or one job of it, as a normalized checks payload.

    Without ``attempt`` the run is read at the attempt of the job, or else at its
    latest attempt.

    Returns:
        The payload, plus the attempt, status, and conclusion of the run.

    Raises:
        _SourceError: A read failed, or the job belongs to another run or attempt.
    """
    base = f"repos/{owner}/{repo}/actions"
    jobs: list[_Json] = []
    if job_id:
        job = _get_object(f"{base}/jobs/{job_id}", f"Job {job_id}")
        job_run, job_attempt = job.get("run_id"), job.get("run_attempt")
        if job_run != run_id:
            message = f"Job {job_id} belongs to run {job_run}, not run {run_id}"
            raise _SourceError(message, 1, "InvalidParams")
        if attempt and job_attempt != attempt:
            message = f"Job {job_id} belongs to attempt {job_attempt}, not attempt {attempt}"
            raise _SourceError(message, 1, "InvalidParams")
        attempt = job_attempt
        jobs = [job]
    run_name = _run_name(run_id, attempt)
    run = _get_object(_run_endpoint(base, run_id, attempt), run_name[0].upper() + run_name[1:])
    run_attempt = run.get("run_attempt") or attempt
    # A rerun can start between the two reads, so the jobs come from this attempt.
    jobs = jobs or _read_run_jobs(base, run_id, run_attempt)
    return {
        "Checks": [_job_to_check(job) for job in jobs],
        "RunAttempt": run_attempt,
        "RunStatus": run.get("status"),
        "RunConclusion": run.get("conclusion"),
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


_HELP_EPILOG = """\
examples:
  %(prog)s --pull-request 123
  %(prog)s --pull-request 123 --check-name "build" --max-lines 200
  %(prog)s --run-id 44220804544
  %(prog)s --run-id 44220804544 --job-id 132465798012
  %(prog)s --run-id 44220804544 --attempt 1 --check-name "build" --tail-lines 500

exit codes:
  0  success (logs retrieved, or no failing checks)
  1  invalid parameters
  2  config or usage error
  3  external error (API failure; PR, run, attempt, or job not found;
     no run log readable)
  4  auth error
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch logs from failing GitHub Actions checks on a PR or a workflow run.",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--owner", default="", help="Repository owner")
    parser.add_argument("--repo", default="", help="Repository name")
    parser.add_argument(
        "--pull-request",
        type=int,
        default=0,
        help="PR number (standalone mode)",
    )
    parser.add_argument(
        "--run-id",
        type=int,
        default=0,
        help="Workflow run ID (run mode). Reads the run's failed jobs; needs no PR.",
    )
    parser.add_argument(
        "--job-id",
        type=int,
        default=0,
        help="Only read this job of --run-id. Accepts a job of an earlier attempt.",
    )
    parser.add_argument(
        "--attempt",
        type=int,
        help=(
            "Read this attempt of --run-id; 1 is the original run (default: the "
            "attempt of --job-id, or else the latest)."
        ),
    )
    parser.add_argument(
        "--checks-input",
        default="",
        help="JSON string from get_pr_checks.py output (pipeline mode). Use '-' for stdin.",
    )
    parser.add_argument(
        "--max-lines",
        type=int,
        default=160,
        help="Maximum lines to extract per failure snippet (default: 160)",
    )
    parser.add_argument(
        "--context-lines",
        type=int,
        default=30,
        help="Lines of context before/after failure markers (default: 30)",
    )
    parser.add_argument(
        "--tail-lines",
        type=int,
        default=0,
        help="Also return the last N lines of each log, in Tail (default: 0, no tail)",
    )
    parser.add_argument(
        "--check-name",
        action="append",
        default=[],
        help=(
            "Only report the failing check with this name (case-insensitive). "
            "Repeat for several checks. Fails when no check has the name."
        ),
    )
    add_output_format_arg(parser)
    return parser


def _check_source(args: argparse.Namespace) -> None:
    """Reject flags that are out of range or name no single log source.

    Raises:
        _SourceError: The message names the conflict.
    """
    problem = ""
    if args.run_id < 0 or args.job_id < 0:
        problem = "--run-id and --job-id must be positive"
    elif args.attempt is not None and args.attempt < 1:
        problem = "--attempt must be positive"
    elif args.tail_lines < 0:
        problem = "--tail-lines must not be negative"
    elif args.job_id and not args.run_id:
        problem = "--job-id requires --run-id"
    elif args.attempt and not args.run_id:
        problem = "--attempt requires --run-id"
    elif args.run_id and (args.pull_request or args.checks_input):
        problem = "--run-id cannot be combined with --pull-request or --checks-input"
    elif not (args.run_id or args.checks_input or args.pull_request > 0):
        problem = "One of --pull-request, --run-id, or --checks-input is required"
    if problem:
        raise _SourceError(problem, 1, "InvalidParams")


def _source_fields(args: argparse.Namespace, pr_number: int, payload: _Json) -> _Json:
    """Name where the logs came from.

    Returns:
        The output fields for the pull request or the run.
    """
    if not args.run_id:
        return {"PullRequest": pr_number}
    return {
        "PullRequest": None,
        "RunId": args.run_id,
        "RunAttempt": payload.get("RunAttempt"),
        "RunStatus": payload.get("RunStatus"),
        "RunConclusion": payload.get("RunConclusion"),
    }


def _no_failing_summary(source: _Json, args: argparse.Namespace) -> str:
    """Summarize an empty result without implying that an unfinished or red run passed.

    Returns:
        One sentence.
    """
    named = f"No failing checks among the named checks: {', '.join(args.check_name)}"
    if not source.get("RunId"):
        return named if args.check_name else "No failing checks to analyze"
    run = _run_name(source["RunId"], source["RunAttempt"])
    if args.check_name:
        return f"{named} ({run})"
    if args.job_id:
        return f"Job {args.job_id} of {run} has not failed"
    if source["RunStatus"] != "completed":
        return f"No failed job yet; {run} is {source['RunStatus']}"
    return f"No failed job in {run}; the run concluded {source['RunConclusion']}"


def _write_no_failing_output(
    header: _Json,
    summary: str,
    merge_ref_unusable: bool,
    merge_ref_payload: _Json,
    fmt: str,
) -> int:
    if merge_ref_unusable:
        _write_merge_ref_error(merge_ref_payload, fmt)
        return 1

    red_run = str(header.get("RunConclusion") or "").upper() in _FAILING_CONCLUSIONS
    write_skill_output(
        {
            **header,
            "FailingChecks": 0,
            "Message": summary if "RunId" in header else "No failing checks found",
            "CheckLogs": [],
        },
        output_format=fmt,
        human_summary=summary,
        status="WARNING" if red_run else "PASS",
        script_name="get_pr_check_logs.py",
    )
    return 0


def _check_log_summary(check_logs: list[_Json]) -> str:
    logs_found = sum(1 for log in check_logs if log.get("Snippets"))
    external = sum(1 for log in check_logs if log.get("LogSource") == "external")
    run_scope = sum(
        1 for log in check_logs if log.get("LogScopeReason") and log["LogScope"] == "run"
    )
    if external > 0:
        summary = (
            f"Analyzed {len(check_logs)} failing check(s): "
            f"{logs_found} with logs, {external} external (logs not accessible)"
        )
    else:
        summary = (
            f"Analyzed {len(check_logs)} failing check(s) "
            f"with {logs_found} containing failure snippets"
        )
    if run_scope:
        summary += f"; {run_scope} show the log of the whole run, not of the job"
    return summary


def _visible_controls(text: str) -> str:
    """Make terminal control and format characters visible, except newline and tab.

    CI logs hold text that a pull request controls. Stripping escapes once is not
    enough for a terminal, because a nested escape can form a new one.

    Returns:
        The text with each such character as a ``\\uXXXX`` escape.
    """
    return "".join(
        char
        if char in "\n\t" or unicodedata.category(char) not in {"Cc", "Cf"}
        else f"\\u{ord(char):04x}"
        for char in text
    )


def _snippet_text(snippet: _Json) -> str:
    """Lay out one snippet for a terminal.

    Returns:
        The context, under the name of its step when the log gives one.
    """
    if "Step" not in snippet:
        return str(snippet["Context"])
    return f"--- {snippet['Job']} / {snippet['Step']} ---\n{snippet['Context']}"


def _log_text(check_logs: list[_Json]) -> str:
    """Lay out the failure snippets and the tail for a terminal, one block per check.

    Returns:
        The text, with the reason in place of a log that could not be read.
    """
    lines: list[str] = []
    for log in check_logs:
        scope = log.get("LogScope")
        lines.append(f"\n=== {log['Name']}{f' ({scope} log)' if scope else ''} ===")
        lines.extend(_snippet_text(snippet) for snippet in log["Snippets"])
        if not log["Snippets"]:
            lines.append(log.get("Error") or log.get("Note") or "No failure text in the log")
        if "Tail" in log:
            lines.append(f"--- tail ---\n{log['Tail']}")
    return _visible_controls("\n".join(lines))


def _load_payload(
    args: argparse.Namespace,
    owner: str,
    repo: str,
    fmt: str,
) -> tuple[_Json | None, int, int]:
    """Read checks from the one source the flags name.

    Returns:
        The payload, the PR number (0 when unknown), and the exit code.
    """
    pr_number = args.pull_request
    if args.run_id:
        run = _payload_from_run(owner, repo, args.run_id, args.job_id, args.attempt)
        return run, pr_number, 0
    if args.checks_input:
        return _payload_from_checks_input(args.checks_input, pr_number, fmt)
    payload, exit_code = _payload_from_pull_request(owner, repo, pr_number, fmt)
    return payload, pr_number, exit_code


def _write_check_logs(output: _Json, fmt: str) -> int:
    """Write the logs of the failing checks.

    Returns:
        The exit code.
    """
    check_logs = output["CheckLogs"]
    run_id = output.get("RunId")
    # The caller asked for this run's logs, so reading none of them is a failure.
    if run_id and all(log["LogSource"] == "error" for log in check_logs):
        write_skill_error(
            _visible_controls(f"No log could be read for run {run_id}: {check_logs[0]['Error']}"),
            3,
            error_type="ApiError",
            output_format=fmt,
            script_name="get_pr_check_logs.py",
            extra=output,
        )
        return 3

    write_skill_output(
        output,
        output_format=fmt,
        human_summary=_check_log_summary(check_logs),
        status="FAIL",
        script_name="get_pr_check_logs.py",
    )
    if fmt == "human":
        print(_log_text(check_logs))

    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    fmt = get_output_format(args.output_format)
    # Run mode reads REST only, so a session that refuses GraphQL must not block it.
    assert_gh_authenticated(rest_only=bool(args.run_id))

    if args.checks_input == "-" and not args.run_id:
        args.checks_input = sys.stdin.read()
    try:
        _check_source(args)
        resolved = resolve_repo_params(args.owner, args.repo)
        owner = resolved.owner
        repo = resolved.repo
        payload, pr_number, exit_code = _load_payload(args, owner, repo, fmt)
    except _SourceError as exc:
        write_skill_error(
            str(exc),
            exc.code,
            error_type=exc.error_type,
            output_format=fmt,
            script_name="get_pr_check_logs.py",
        )
        return exc.code
    if exit_code:
        return exit_code
    if payload is None:
        return 1

    failing_checks, merge_ref_unusable, merge_ref_warning, exit_code = _failing_checks_from_payload(
        payload, fmt, args.check_name
    )
    if exit_code:
        return exit_code
    if failing_checks is None:
        return 1

    source = _source_fields(args, pr_number, payload)
    header = {"Owner": owner, "Repo": repo, **source, "CheckNames": args.check_name}
    if not failing_checks:
        summary = _no_failing_summary(source, args)
        return _write_no_failing_output(header, summary, merge_ref_unusable, payload, fmt)

    excerpt = LogExcerpt(args.max_lines, args.context_lines, args.tail_lines)
    check_logs = get_check_logs(owner, repo, failing_checks, excerpt)
    output = {**header, "FailingChecks": len(failing_checks), "CheckLogs": check_logs}
    if merge_ref_warning:
        output["MergeRefWarning"] = merge_ref_warning

    return _write_check_logs(output, fmt)


if __name__ == "__main__":
    raise SystemExit(main())
