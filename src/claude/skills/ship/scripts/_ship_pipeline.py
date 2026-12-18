"""Read a PR's pipeline state for the ship preflight: GitHub checks or Azure DevOps policies.

``check_pipeline`` returns one ``Check`` named ``pipeline`` with a state of
PASS, FAIL, PENDING, or DEFERRED, or a ``Halt`` when a query fails. It never
changes the PR. ``ship_preflight.py`` owns the deadline and the terminal line.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import _ship_common as common
    import _ship_repo as repo_mod
    import ship_detect as detect_mod
    from ship_detect import Context, Halt
else:
    common = sys.modules["_ship_common"]
    detect_mod = common.load_sibling("ship_detect")
    repo_mod = common.load_sibling("_ship_repo")
    # One Halt type across the ship scripts, so a detect-side halt reads as a halt here.
    Halt = detect_mod.Halt

POLL_SECONDS = 30
CHECKS_TIMEOUT_SECONDS = 300
# Seconds of the shared run budget kept for the calls after a wait.
RESERVE_SECONDS = 120
MAX_LISTED = 10
# get_pr_checks.py exits 7 for a timeout or an incomplete rollup of required checks.
_CHECKS_INCOMPLETE_EXIT = 7


@dataclass(frozen=True)
class Check:
    name: str
    state: str
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.state in {"FAIL", "dirty"}


def _github_head(
    ctx: Context, pr: int, owner: repo_mod.RepoRef | None, host: str | None
) -> tuple[str, str, repo_mod.RepoRef] | Halt:
    """Return the head branch, head SHA, and owning repository of PR ``pr``.

    The first read finds the PR as ``gh`` resolves the number. A later read
    names that repository, so it cannot drift to a PR with the same number in
    another repository.

    The URL host is data that ``gh`` returned, so it must equal ``host``, the
    web host of origin (issue #7786). The owner and repository may differ from
    origin: a fork PR lives in another repository on the same host. A None
    ``host`` means origin names no web host, so it halts before any read.

    Returns:
        The head branch, head SHA, and owning repository, or a Halt when origin
        names no web host, a query fails, or the URL names another host.
    """
    if host is None:
        return Halt(
            "checks-query-failed",
            common.EXIT_EXTERNAL,
            f"origin host {ctx.remote_host} is not a GitHub host; set origin to the https URL",
        )
    repo = ["--repo", f"{owner.host}/{owner.owner}/{owner.repo}"] if owner else []
    done = common.run(
        ["gh", "pr", "view", str(pr), *repo, "--json", "headRefName,headRefOid,url"], cwd=ctx.root
    )
    if done.returncode != 0:
        return detect_mod.query_halt("checks-query-failed", done)
    data = common.parse_json(done.stdout)
    if not isinstance(data, dict) or not data.get("headRefName") or not data.get("headRefOid"):
        return Halt("checks-query-failed", common.EXIT_EXTERNAL, f"PR {pr} head did not parse")
    url = str(data.get("url") or "")
    owner = repo_mod.pr_repo(url, pr)
    if owner is None:
        return Halt(
            "checks-query-failed", common.EXIT_EXTERNAL, f"PR {pr} URL did not parse: {url}"
        )
    if owner.host != host:
        return Halt(
            "checks-query-failed",
            common.EXIT_EXTERNAL,
            f"PR {pr} URL host {owner.host} is not the origin host {host}",
        )
    return str(data["headRefName"]), str(data["headRefOid"]), owner


def _binding(ctx: Context, pr: int, branch: str, sha: str, *, after_publish: bool) -> Check | None:
    """Return a non-PASS check when PR ``pr`` does not carry this branch at HEAD.

    Returns:
        None when the PR carries the branch at HEAD, else the non-PASS check.
    """
    if branch != ctx.branch:
        return Check("pipeline", "FAIL", f"pr={pr} head branch {branch} is not {ctx.branch}")
    if sha != ctx.head:
        detail = f"pr={pr} head {sha[:12]} is not HEAD {ctx.head[:12]}"
        if after_publish:
            return Check("pipeline", "PENDING", detail + "; host has not seen the push yet")
        return Check("pipeline", "DEFERRED", detail + "; checks run after publish")
    return None


def _read_github_checks(
    ctx: Context, pr: int, owner: repo_mod.RepoRef, wait_seconds: int
) -> tuple[int, dict[str, Any]] | Check | Halt:
    """Run get_pr_checks.py once; return (exit code, Data), a PENDING check, or a Halt.

    It waits at most ``min(wait_seconds, CHECKS_TIMEOUT_SECONDS)``, and never past the
    run budget less ``RESERVE_SECONDS``. Zero reads once. The helper reads the
    repository that owns the PR, on the origin host that ``_github_head`` pinned.

    Returns:
        The exit code with its Data, a PENDING check, or a Halt.
    """
    left = int(common.remaining_seconds()) - RESERVE_SECONDS
    budget = max(0, min(wait_seconds, CHECKS_TIMEOUT_SECONDS, left))
    helper = common.skill_script("github", "pr", "get_pr_checks.py")
    if not helper.is_file():
        return Halt("checks-query-failed", common.EXIT_CONFIG, "get_pr_checks.py not found")
    argv = [
        sys.executable,
        "-I",
        str(helper),
        "--owner",
        owner.owner,
        "--repo",
        owner.repo,
        "--pull-request",
        str(pr),
        *(["--wait", "--timeout-seconds", str(budget)] if budget else []),
        "--required-only",
        "--output-format",
        "json",
    ]
    done = common.run(argv, cwd=ctx.root, timeout=budget + 60, env={"GH_HOST": owner.host})
    if done.returncode == common.EXIT_AUTH:
        return Halt("auth-failed", common.EXIT_AUTH, "check query was not authorized")
    lines = done.stdout.strip().splitlines()
    envelope = common.parse_json(lines[-1]) if lines else None
    data = envelope.get("Data") if isinstance(envelope, dict) else None
    if done.returncode == _CHECKS_INCOMPLETE_EXIT:
        # This exit is a timeout or an incomplete rollup, and it can still carry a
        # failed required check, so the Data decides when it parses.
        if isinstance(data, dict):
            return _CHECKS_INCOMPLETE_EXIT, data
        return Check("pipeline", "PENDING", f"pr={pr} required checks still running")
    if not isinstance(data, dict) or done.returncode not in {0, 1}:
        error = envelope.get("Error") if isinstance(envelope, dict) else None
        message = error.get("Message") if isinstance(error, dict) else None
        reason = message or common.cause_line(done.stderr, "")
        detail = f"get_pr_checks exit {done.returncode}" + (f": {reason}" if reason else "")
        return Halt("checks-query-failed", common.EXIT_EXTERNAL, detail)
    return done.returncode, data


def _github_verdict(ctx: Context, pr: int, code: int, data: dict[str, Any]) -> Check:
    """Turn one get_pr_checks.py result into PASS, PENDING, or FAIL. Exit 0 alone is not green.

    Returns:
        The PASS, PENDING, or FAIL check for PR ``pr``.
    """
    if code == 0 and data.get("RequiredState") == "SUCCESS" and data.get("AllPassing") is True:
        return Check("pipeline", "PASS", f"pr={pr} head={ctx.head[:12]}")
    if (code == _CHECKS_INCOMPLETE_EXIT or data.get("RequiredState") == "PENDING") and not data.get(
        "FailedRequiredChecks"
    ):
        # Read without waiting, or the wait ended early: still running, not failed.
        pending = _names(data, "pending", "PendingRequiredChecks")
        return Check("pipeline", "PENDING", f"pr={pr} required checks still running{pending}")
    detail = f"pr={pr} required={data.get('RequiredState')} all_passing={data.get('AllPassing')}"
    for label, key in (
        ("failed", "FailedRequiredChecks"),
        ("missing", "MissingRequiredChecks"),
        ("pending", "PendingRequiredChecks"),
    ):
        detail += _names(data, label, key)
    if data.get("MergeRefUsable") is False:
        # A conflicting branch has no merge ref, so CI cannot run: name that cause.
        detail += f" merge_state={data.get('MergeState')}"
        if data.get("MergeStateWarning"):
            detail += f" ({data.get('MergeStateWarning')})"
    return Check("pipeline", "FAIL", detail)


def _more(total: int) -> str:
    """`` (+N more)`` when a list was cut at ``MAX_LISTED``, else ''.

    Returns:
        The ``(+N more)`` text, or an empty string.
    """
    return f" (+{total - MAX_LISTED} more)" if total > MAX_LISTED else ""


def _names(data: dict[str, Any], label: str, key: str) -> str:
    """Return `` label=a,b`` for up to 10 check names under ``key``, or ''.

    Returns:
        The ``label=a,b`` text, or an empty string when no name is listed.
    """
    items = list(data.get(key) or [])
    names = [str(i.get("Name", i)) if isinstance(i, dict) else str(i) for i in items[:MAX_LISTED]]
    return f" {label}=" + ",".join(names) + _more(len(items)) if names else ""


def _github_pipeline(
    ctx: Context, *, pr: int, after_publish: bool, wait_seconds: int
) -> Check | Halt:
    """Read CI only for PR ``pr`` at this branch and HEAD, and re-check the head after.

    The host is pinned from the origin remote before the first query (issue #7786).

    Returns:
        The pipeline check, or a Halt when a query fails, when origin names no
        GitHub web host, or when a PR URL names another host.
    """
    # Pin the host from the origin remote before any query: the PR URL that gh
    # returns is data and never picks where an authenticated call goes.
    host = repo_mod.web_host(ctx.remote_host)
    before = _github_head(ctx, pr, None, host)
    if isinstance(before, Halt):
        return before
    branch, sha, owner = before
    mismatch = _binding(ctx, pr, branch, sha, after_publish=after_publish)
    if mismatch is not None:
        return mismatch
    read = _read_github_checks(ctx, pr, owner, wait_seconds)
    if not isinstance(read, tuple):
        return read
    after = _github_head(ctx, pr, owner, host)
    if isinstance(after, Halt):
        return after
    if after != before:
        return Check("pipeline", "PENDING", f"pr={pr} head moved during the check")
    return _github_verdict(ctx, pr, *read)


def _ado_policy_rows(ctx: Context, pr: int) -> list[dict[str, Any]] | Halt:
    done = common.run(
        [
            "az",
            "repos",
            "pr",
            "policy",
            "list",
            "--id",
            str(pr),
            "--query",
            (
                "[?configuration.isBlocking && configuration.isEnabled && "
                "configuration.type.displayName=='Build'].{status: status, buildId: context.buildId}"
            ),
            "--output",
            "json",
        ],
        cwd=ctx.root,
    )
    if done.returncode != 0:
        return detect_mod.query_halt("pipeline-query-failed", done)
    rows = common.parse_json(done.stdout)
    if not isinstance(rows, list):
        return Halt("pipeline-query-failed", common.EXIT_EXTERNAL, "policy list did not parse")
    return [
        row
        for row in rows
        if isinstance(row, dict) and row.get("status") not in (None, "", "notApplicable")
    ]


def _ado_state(ctx: Context, pr: int) -> dict[str, Any] | Halt:
    done = common.run(
        [
            "az",
            "repos",
            "pr",
            "show",
            "--id",
            str(pr),
            "--query",
            (
                "{source: sourceRefName, head: lastMergeSourceCommit.commitId, "
                "merge: lastMergeCommit.commitId}"
            ),
            "--output",
            "json",
        ],
        cwd=ctx.root,
    )
    if done.returncode != 0:
        return detect_mod.query_halt("pipeline-query-failed", done)
    data = common.parse_json(done.stdout)
    if not isinstance(data, dict):
        return Halt("pipeline-query-failed", common.EXIT_EXTERNAL, "pr show did not parse")
    return data


def _is_build_id(value: object) -> bool:
    """A host-returned build id is a positive int; a bool is not one.

    Returns:
        True for a positive int that is not a bool.
    """
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def _ado_evaluate(
    ctx: Context, pr: int, rows: list[dict[str, Any]], state: dict[str, Any]
) -> Check | Halt:
    merge_commit = str(state.get("merge") or "")
    if not merge_commit:
        return Check("pipeline", "FAIL", f"pr={pr} has no merge commit to compare builds against")
    failures = []
    for row in rows:
        status = str(row.get("status"))
        build_id = row.get("buildId")
        # The id reaches az as an argument, so only a positive integer is trusted.
        if status != "approved" or not _is_build_id(build_id):
            failures.append(f"policy={status} build={build_id}")
            continue
        build = common.run(
            [
                "az",
                "pipelines",
                "build",
                "show",
                "--id",
                str(build_id),
                "--query",
                "{result: result, sourceVersion: sourceVersion}",
                "--output",
                "json",
            ],
            cwd=ctx.root,
        )
        if build.returncode != 0:
            return detect_mod.query_halt("pipeline-query-failed", build)
        info = common.parse_json(build.stdout)
        if not isinstance(info, dict):
            return Halt("pipeline-query-failed", common.EXIT_EXTERNAL, "build show did not parse")
        if info.get("result") != "succeeded" or info.get("sourceVersion") != merge_commit:
            failures.append(
                f"build={build_id} result={info.get('result')} at={info.get('sourceVersion')}"
            )
    if failures:
        listed = "; ".join(failures[:MAX_LISTED]) + _more(len(failures))
        return Check("pipeline", "FAIL", f"pr={pr} merge={merge_commit} {listed}")
    return Check("pipeline", "PASS", f"pr={pr} builds={len(rows)} merge={merge_commit}")


def _ado_moved(ctx: Context, pr: int, state: dict[str, Any]) -> Check | Halt | None:
    """Re-read the PR after a check; PENDING when its head or merge commit moved.

    Returns:
        A PENDING check, or a Halt, when the PR moved or a read failed; else None.
    """
    again = _ado_state(ctx, pr)
    if isinstance(again, Halt):
        return again
    if again.get("head") != state.get("head"):
        return Check("pipeline", "PENDING", f"pr={pr} head moved during the check")
    if again.get("merge") != state.get("merge"):
        # The builds ran against a newer merge commit: check them again.
        return Check("pipeline", "PENDING", f"pr={pr} merge commit moved during the check")
    return None


def _ado_pipeline(ctx: Context, *, pr: int, after_publish: bool, wait_seconds: int) -> Check | Halt:
    state = _ado_state(ctx, pr)
    if isinstance(state, Halt):
        return state
    source = str(state.get("source") or "")
    branch = source.removeprefix("refs/heads/")
    mismatch = _binding(ctx, pr, branch, str(state.get("head") or ""), after_publish=after_publish)
    if mismatch is not None:
        return mismatch
    # Leave room for the evaluation calls after the wait, inside the run budget.
    left = max(0.0, common.remaining_seconds() - RESERVE_SECONDS)
    call_end = time.monotonic() + min(wait_seconds, left)
    while True:
        rows = _ado_policy_rows(ctx, pr)
        if isinstance(rows, Halt):
            return rows
        pending = [row for row in rows if row.get("status") in ("queued", "running")]
        if rows and not pending:
            verdict = _ado_evaluate(ctx, pr, rows, state)
            return _ado_moved(ctx, pr, state) or verdict
        if not rows and not after_publish:
            return Check("pipeline", "FAIL", f"pr={pr} has no blocking build policy evaluation")
        remaining = call_end - time.monotonic()
        if remaining <= 0:
            seen = (
                f"{len(pending)} of {len(rows)} queued or running"
                if rows
                else "no blocking build policy has evaluated yet"
            )
            return Check("pipeline", "PENDING", f"pr={pr} {seen}")
        time.sleep(min(POLL_SECONDS, remaining))


def check_pipeline(
    ctx: Context, pr: int | None, wait_seconds: int, *, after_publish: bool
) -> Check | Halt:
    if pr is None:
        return Check("pipeline", "DEFERRED", "no open PR yet")
    if ctx.host == "github":
        return _github_pipeline(ctx, pr=pr, after_publish=after_publish, wait_seconds=wait_seconds)
    return _ado_pipeline(ctx, pr=pr, after_publish=after_publish, wait_seconds=wait_seconds)
