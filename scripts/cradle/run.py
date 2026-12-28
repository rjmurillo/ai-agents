"""Run one worker copy on one scenario and write down what it did."""

from __future__ import annotations

import base64
import json
import os
import shutil
import stat
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, NamedTuple

from scripts.cradle.proxy import TOKEN_FIELDS, GatewayLog, serving
from scripts.cradle.record import REPO_ROOT, SCHEMA_VERSION, Record
from scripts.cradle.sandbox import CradleError, Sandbox, host_environment, read_upstream
from scripts.cradle.stream import read_transcript
from scripts.oneshot_cases.sandbox import (
    borrow_history,
    fresh_history,
    git,
    inside,
    regular_files,
    run_process,
)

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from scripts.cradle.proxy import Upstream
    from scripts.cradle.scenario import Scenario
    from scripts.cradle.stream import Transcript
    from scripts.friction_judge.schema import JsonValue

TIMEOUT_SECONDS = 3600.0
GIT_TIMEOUT_SECONDS = 180.0
MAX_REQUESTS = 400
MAX_BUDGET_USD = 10.0
#: Claude Code keeps the dollar limit, but the worker can call the gateway without it.
#: So the proxy stops a run at about twice the limit. One dollar bought 283,000 input
#: tokens or their worth in the first measured run (claude-opus-5-6, 2026-12-28).
UNITS_PER_USD = 283_000
HTTP_OK = 200
#: These two make the provider fetch pages. The proxy refuses them as well.
WEB_TOOLS = "WebSearch,WebFetch"
#: Output goes to files, so a killed run keeps what it wrote and bytes stay bytes.
TO_FILES = 'folder=$1; shift; exec "$@" <"$folder/brief" >"$folder/stdout" 2>"$folder/stderr"'
NO_RESULT: Mapping[str, JsonValue] = MappingProxyType(
    {"tree_sha": None, "diff": None, "diff_encoding": "utf-8", "changed_paths": None}
)
NO_SETTINGS: Mapping[str, str] = MappingProxyType({})


class Subject(NamedTuple):
    """What runs: the model pick, the settings under test, and the limits."""

    model: str
    effort: str
    arm: str = "baseline"
    attempt: int = 1
    #: Environment settings that an experiment changes, such as the compaction window.
    settings: Mapping[str, str] = NO_SETTINGS
    max_budget_usd: float = MAX_BUDGET_USD
    max_requests: int = MAX_REQUESTS
    timeout: float = TIMEOUT_SECONDS


class Finished(NamedTuple):
    """How the process ended. No exit code means that the time ran out."""

    code: int | None
    stream: bytes
    stderr: str
    wall_seconds: float


def worker_argv(subject: Subject) -> list[str]:
    """Build the Claude Code command. The brief comes in on stdin.

    Returns:
        The command line.
    """
    return [
        "/opt/cradle/bin/claude",
        "--print",
        *("--model", subject.model, "--effort", subject.effort),
        *("--setting-sources", "project"),
        *("--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}'),
        *("--permission-mode", "bypassPermissions", "--disallowedTools", WEB_TOOLS),
        *("--output-format", "stream-json", "--verbose", "--no-session-persistence"),
        *("--max-budget-usd", str(subject.max_budget_usd)),
    ]


def launch(
    argv: Sequence[str],
    brief: str,
    folder: Path,
    timeout: float,
    extra: Mapping[str, str] = NO_SETTINGS,
) -> Finished:
    """Run a host command with its input and its output in files of ``folder``.

    Returns:
        How the command ended.

    Raises:
        CradleError: The command could not start.
    """
    (folder / "brief").write_text(brief, encoding="utf-8")
    command = ["/bin/sh", "-c", TO_FILES, "sh", str(folder), *argv]
    started = time.monotonic()
    code, _, _, detail = run_process(
        command, folder, host_environment() | dict(extra), timeout=timeout
    )
    wall = round(time.monotonic() - started, 1)
    if code is None and not detail.startswith("timed out"):
        raise CradleError(detail)
    stderr = (folder / "stderr").read_text("utf-8", "replace")
    return Finished(code, (folder / "stdout").read_bytes(), stderr, wall)


def export_files(repo: Path, sha: str, tree: Path) -> None:
    """Write every file of a commit, with no git metadata.

    ``git archive`` would leave out ``.gitignore``, which this repository marks
    ``export-ignore``, and a worker copy would then commit its caches.
    """
    tree.mkdir(parents=True)
    index = {"GIT_INDEX_FILE": str(tree.with_name(f"{tree.name}.index"))}
    own_git(repo, "read-tree", sha, extra=index)
    own_git(repo, "checkout-index", "--all", f"--prefix={tree}/", extra=index)


def prepare(repo: Path, scenario: Scenario, workspace: Path) -> None:
    """Write the launch base with a one-commit history that holds no later fix.

    Raises:
        CradleError: The new tree is not the tree of the launch base.
    """
    export_files(repo, scenario.base_sha, workspace)
    fresh_history(workspace)
    want = own_git(repo, "rev-parse", f"{scenario.base_sha}^{{tree}}")
    if own_git(workspace, "rev-parse", "HEAD^{tree}") != want:
        message = f"the exported tree is not the tree of {scenario.base_sha}"
        raise CradleError(message)
    git(workspace, "branch", "-M", "main")
    git(workspace, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(workspace, "config", "user.name", "factory-worker")
    git(workspace, "config", "user.email", "factory-worker@example.invalid")
    git(workspace, "remote", "add", "origin", f"https://github.com/{scenario.repo}.git")


def own_git(tree: Path, *args: str, extra: Mapping[str, str] = NO_SETTINGS) -> bytes:
    """Run git with no user or system config, since the worker chose the attributes.

    Returns:
        The stdout, byte for byte.

    Raises:
        CradleError: The command failed.
    """
    env = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", **extra}
    with tempfile.TemporaryDirectory(prefix="cradle-git-") as folder:
        done = launch(["git", "-C", str(tree), *args], "", Path(folder), GIT_TIMEOUT_SECONDS, env)
    if done.code != 0:
        message = f"git {args[0]} exited {done.code}: {done.stderr[-300:]}"
        raise CradleError(message)
    return done.stream


def unlock(tree: Path) -> None:
    """Make every file readable. A worker can take that right away, and hide its work."""
    left = [tree]
    while left:
        folder = left.pop()
        folder.chmod(0o700)
        for path in folder.iterdir():
            mode = path.lstat().st_mode
            if stat.S_ISDIR(mode):
                left.append(path)
            elif stat.S_ISREG(mode) and not mode & stat.S_IRUSR:
                path.chmod(stat.S_IMODE(mode) | 0o600)


def copy_files(source: Path, target: Path) -> None:
    """Make the regular files of ``target`` match ``source``. No symlink is followed."""
    before, after = regular_files(target), regular_files(source)
    for path in before.keys() - after.keys():
        before[path].unlink()
    for path, held in after.items():
        place = inside(target, path)
        if place.is_symlink() or place.is_dir():
            continue
        place.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(held, place)


def collect_result(repo: Path, base_sha: str, workspace: Path, scratch: Path) -> Record:
    """Compare the workspace with the launch base in a repository of the host's own.

    The worker owned the workspace, its ``.git`` included, so no git command runs
    there: a planted config would run on the host. Files that the ignore rules
    cover are left out.

    Returns:
        The ``result`` part of a record.
    """
    tree = scratch / "result"
    export_files(repo, base_sha, tree)
    borrow_history(repo, base_sha, tree)
    unlock(workspace)
    copy_files(workspace, tree)
    own_git(tree, "add", "-A")
    changes = ("diff", "--cached", "--no-renames", "--no-ext-diff", "--no-textconv")
    raw = own_git(tree, *changes, "--binary", "HEAD")
    names = own_git(tree, *changes, "--name-only", "-z", "HEAD")
    try:
        diff, encoding = raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        diff, encoding = base64.b64encode(raw).decode("ascii"), "base64"
    return {
        "tree_sha": own_git(tree, "write-tree").decode("ascii").strip(),
        "diff": diff,
        "diff_encoding": encoding,
        "changed_paths": [name for name in names.decode("utf-8", "replace").split("\0") if name],
    }


def judge_status(done: Finished, script: Transcript, log: GatewayLog) -> tuple[str, str]:
    """Say how the run ended. It says nothing about the answer.

    Returns:
        The status, and why.
    """
    result = script.result
    kind = str(result.get("subtype"))
    error = bool(result.get("is_error"))
    seen = {action["id"] for action in script.actions}
    strays, lost = seen - log.tool_uses, log.tool_uses - seen
    silence = f"no result, exit {done.code}: {done.stderr.strip()[-300:]}"
    broken = error and (kind == "success" or not script.actions)
    #: The first line that holds decides.
    ends = (
        (done.code is None, "timed_out", f"stopped after {done.wall_seconds} s"),
        (strays, "infrastructure_error", "the stream has tool calls that the gateway never sent"),
        (log.exhausted, "budget_exhausted", "used all the model calls or tokens"),
        (kind == "error_max_budget_usd", "budget_exhausted", "used the dollar limit"),
        (not result, "infrastructure_error", silence),
        (broken, "infrastructure_error", str(result.get("result") or kind)[:300]),
        (error or kind != "success", "failed", kind),
        (lost, "infrastructure_error", "the stream lacks tool calls that the gateway sent"),
    )
    return next(((status, why) for hit, status, why in ends if hit), ("completed", ""))


def _usage(log: GatewayLog, script: Transcript, wall: float) -> Record:
    """Add up the host-side log, so subagents count and the worker cannot change it.

    Returns:
        The ``usage`` part of a record.
    """
    totals: Record = {}
    for name in TOKEN_FIELDS:
        counts = [row[name] for row in log.requests if row["http_status"] == HTTP_OK]
        totals[name] = None if not counts or None in counts else sum(counts)
    cost = script.result.get("total_cost_usd")
    known = cost if isinstance(cost, int | float) else None
    return {**totals, "cost_usd": known, "wall_seconds": wall}


def _reasons(record: Record) -> dict[str, str]:
    """Explain each null that has no reason in its own row.

    Returns:
        The ``unmeasured`` part of a record.
    """
    cut = "a model reply ended before it reported tokens, or none arrived"
    fixed = {
        "subject.harness_version": "the run ended before the harness reported it",
        "final_message": "the run ended before a message",
        "usage.cost_usd": "the harness reports cost at the end of a run only",
        **{f"usage.{name}": cut for name in TOKEN_FIELDS},
    }
    held = {
        "subject.harness_version": record["subject"]["harness_version"],
        "final_message": record["final_message"],
        **{f"usage.{name}": value for name, value in record["usage"].items()},
    }
    reasons = {path: fixed[path] for path, value in held.items() if value is None}
    reasons |= {
        f"result.{name}": "the host could not read the final files"
        for name, value in record["result"].items()
        if value is None
    }
    reasons |= {
        f"inputs.{name}": "the run ended before the harness reported it"
        for name in ("tools", "skills")
        if record["inputs"][name] is None
    }
    if any(row["http_status"] is None for row in record["requests"]):
        reasons["requests[].http_status"] = "the run ended before the gateway answered"
    reasons |= {
        f"requests[].{name}": "the reply was an error or ended early"
        for name in TOKEN_FIELDS
        if any(row[name] is None for row in record["requests"])
    }
    if any(row["tokens_before"] is None for row in record["compactions"]):
        reasons["compactions[].tokens_before"] = "the harness did not report it"
    return reasons


def _swap(record: Record, old: str, new: str) -> Record:
    """Replace text in every string of a record.

    Returns:
        A changed copy.
    """
    before, after = (json.dumps(text, ensure_ascii=False)[1:-1] for text in (old, new))
    changed: Record = json.loads(json.dumps(record, ensure_ascii=False).replace(before, after))
    return changed


def publishable(record: Record, token: str) -> Record:
    """Take the host's home path out of the text. The diff keeps its bytes.

    A record that holds the gateway token means that the sandbox leaked, so the
    token is removed everywhere and the run does not count.

    Returns:
        A record that can be committed.
    """
    diff = record["result"]["diff"]
    cleaned = _swap(record, str(Path.home()), "~")
    cleaned["result"]["diff"] = diff
    safe = _swap(cleaned, token, "[removed]")
    if safe != cleaned:
        safe["status"] = "infrastructure_error"
        safe["status_detail"] = "the run saw the gateway token"
    return safe


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class _Work(NamedTuple):
    """What one worker process got and what it left behind."""

    brief: str
    done: Finished
    log: GatewayLog
    result: Record
    started_at: str
    ended_at: str


def _work(
    scenario: Scenario, subject: Subject, venv: Path, repo: Path, upstream: Upstream
) -> _Work:
    """Run the worker process in a folder that is gone afterwards.

    Returns:
        What it left behind.
    """
    log = GatewayLog(subject.max_requests, 2 * subject.max_budget_usd * UNITS_PER_USD)
    brief = scenario.brief()
    with tempfile.TemporaryDirectory(prefix="cradle-", ignore_cleanup_errors=True) as folder:
        scratch = Path(folder)
        workspace, home, control = (scratch / name for name in ("work", "home", "control"))
        prepare(repo, scenario, workspace)
        home.mkdir()
        control.mkdir()
        answers = control / "gh.json"
        answers.write_text(json.dumps(scenario.gh_answers()), encoding="utf-8")
        box = Sandbox(venv, workspace, home, control / "gateway.sock", answers)
        settings = [f"{name}={value}" for name, value in subject.settings.items()]
        argv = box.argv(["env", *settings, *worker_argv(subject)])
        started_at = _now()
        with serving(box.socket, upstream, log):
            done = launch(argv, brief, control, subject.timeout)
        ended_at = _now()
        try:
            result = collect_result(repo, scenario.base_sha, workspace, scratch)
        except (CradleError, OSError) as exc:
            # The run is paid for, so keep the rest of the record.
            result = {**NO_RESULT, "error": str(exc)[:300]}
    return _Work(brief, done, log, result, started_at, ended_at)


def run_scenario(
    scenario: Scenario, subject: Subject, venv: Path, repo: Path = REPO_ROOT
) -> Record:
    """Run one worker copy from launch base to record.

    Returns:
        The run record.
    """
    upstream = read_upstream(os.environ)
    work = _work(scenario, subject, venv, repo, upstream)
    script = read_transcript(work.done.stream)
    status, detail = judge_status(work.done, script, work.log)
    if lost_result := work.result.pop("error", None):
        status, detail = "infrastructure_error", f"the final files are unreadable: {lost_result}"
    stamp = work.started_at.replace("-", "").replace(":", "").lower()
    record: Record = {
        "schema_version": SCHEMA_VERSION,
        "run_id": f"{scenario.id}-{subject.arm}-{subject.attempt}-{stamp}",
        "scenario_id": scenario.id,
        "source": {"repo": scenario.repo, "issue": scenario.number},
        "subject": {
            "model": subject.model,
            "effort": subject.effort,
            "harness": "claude-code",
            "harness_version": script.start.get("claude_code_version"),
            "transport": "hub",
            "base_sha": scenario.base_sha,
            "settings": dict(subject.settings),
        },
        "experiment": {"arm": subject.arm, "attempt": subject.attempt},
        "status": status,
        "status_detail": detail,
        "inputs": {
            "brief": work.brief,
            "tools": sorted(script.start["tools"]) if "tools" in script.start else None,
            "skills": sorted(script.start["skills"]) if "skills" in script.start else None,
        },
        "actions": script.actions,
        "compactions": script.compactions,
        "requests": work.log.requests,
        "refused_requests": work.log.refused,
        "final_message": script.result.get("result") or script.last_text or None,
        "result": work.result,
        "usage": _usage(work.log, script, work.done.wall_seconds),
        "started_at": work.started_at,
        "ended_at": work.ended_at,
    }
    record["unmeasured"] = _reasons(record)
    return publishable(record, upstream.token)
