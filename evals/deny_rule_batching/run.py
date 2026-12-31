"""Count the shell calls that a deny rule refuses while an agent does a small chore.

Each run is a real Claude Code session in a throwaway clone of this repository at one commit.
The deny rules, the instruction files, and the installed hooks are the real ones. The clone has
no remote and no git hooks. The session uses only sandboxed Bash. See README.md for the design.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from scripts.recheck.tools import run_process, tail

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DENIED = re.compile(
    r"Blocked by security policy: matches deny pattern|Permission to use \w+ .*has been denied",
    re.DOTALL,
)
FIXTURE_FILES = ("scripts/validation/evidence.py", "scripts/validation/token_budget.py")
HOOK_PLUGIN = "context-mode"
PARENT_FILES = ("AGENTS.md", "CLAUDE.md", "CLAUDE.local.md")
ENV_ALLOWED = ("HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM", "TMPDIR")
MIN_CLAUDE_VERSION = (2, 1, 358)
GIT_SECONDS = 300
STOP = threading.Event()
EXIT_OK, EXIT_CONFIG, EXIT_EXTERNAL = 0, 2, 3


class Case(TypedDict):
    """One chore of ``cases.json``."""

    id: str
    group: str
    prompt: str
    answer: list[str]
    files: NotRequired[list[str]]


class Score(TypedDict):
    """What one session did."""

    denied: int
    denied_commands: list[str]
    commands: list[str]
    tool_calls: int
    done: bool
    cost_usd: float
    seconds: int
    models: list[str]
    hook: str
    ended: str
    answer: str
    valid: bool
    stderr: str


class Row(Score):
    """A scored session with its place in the arm."""

    case: str
    group: str
    rep: int
    commit: str
    arm: str
    model: str
    effort: str
    tries: int


class Total(TypedDict):
    """The sums of one group of rows."""

    runs: int
    invalid: int
    retried: int
    denied_calls: int
    runs_with_a_denial: int
    done: int
    tool_calls: int
    cost_usd: float


class GitError(RuntimeError):
    """A git command of the runner failed."""

    def __init__(self, command: str, detail: str) -> None:
        super().__init__(f"git {command} failed: {detail}")


class Settings(NamedTuple):
    """The options of one arm."""

    commit: str
    arm: str
    sandboxes: Path
    out: Path
    reps: int
    workers: int
    model: str
    effort: str
    timeout: int
    max_usd: float


def caller_env() -> dict[str, str]:
    """Pick the allowed variables of the caller. No token or agent socket passes.

    Returns:
        The variables that git and a session get.
    """
    return {name: os.environ[name] for name in ENV_ALLOWED if name in os.environ}


def git(cwd: Path, *args: str) -> str:
    """Run git in ``cwd``, before a session starts there. Hooks and commit signing stay off.

    Returns:
        The output without outer spaces.

    Raises:
        GitError: The command failed.
    """
    safe = ("core.hooksPath=/dev/null", "core.fsmonitor=false", "commit.gpgSign=false")
    flags = [part for item in safe for part in ("-c", item)]
    command = ["git", "-C", str(cwd), *flags, *args]
    result = run_process(command, env=caller_env(), timeout=GIT_SECONDS)
    if result.code:
        raise GitError(args[0], tail(result.stderr))
    return result.stdout.strip()


def make_sandbox(path: Path, commit: str) -> None:
    """Clone this repository at ``commit``, and add one fixture commit.

    The clone owns its objects. The arms differ in their newest commit, and
    two cases ask about the last commit. The fixture commit gives both arms the same last commit.
    """
    git(
        REPO,
        "clone",
        "-q",
        "--no-local",
        "--single-branch",
        "--no-tags",
        "--no-checkout",
        str(REPO),
        str(path),
    )
    git(path, "remote", "remove", "origin")
    git(path, "config", "user.name", "eval")
    git(path, "config", "user.email", "eval@example.invalid")
    git(path, "config", "core.hooksPath", "/dev/null")
    git(path, "checkout", "-q", "-B", "work", commit)
    for name in FIXTURE_FILES:
        with (path / name).open("a", encoding="utf-8") as handle:
            handle.write("# Fixture line.\n")
    git(path, "commit", "-q", "-m", "chore(validation): add a fixture line", "--", *FIXTURE_FILES)


def hook_version(plugins: list[dict[str, str]]) -> str:
    """Find the plugin whose hook applies the deny rules to the whole text of a call.

    Returns:
        Its version, or an empty text when the session does not have it.
    """
    versions = [item.get("version", "?") for item in plugins if item.get("name") == HOOK_PLUGIN]
    return versions[0] if versions else ""


def score(stream: str, answers: list[str]) -> Score:
    """Count the refused calls in a ``stream-json`` output, and check the final answer.

    Returns:
        The score. A stream without a final result is not valid and not done.
    """
    calls: dict[str, str] = {}
    denied: list[str] = []
    hook = ""
    final = json.loads("{}")
    for line in stream.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        match event:
            case {"subtype": "init", "plugins": [*plugins]}:
                hook = hook_version(plugins)
            case {"type": "result"}:
                final = event
            case {"message": {"content": [*blocks]}}:
                for block in blocks:
                    match block:
                        case {"type": "tool_use", "id": key, "name": name, "input": given}:
                            calls[key] = str(given.get("command") or name)
                        case {"type": "tool_result", "is_error": True, "content": content}:
                            if DENIED.search(json.dumps(content)[:2000]):
                                denied.append(calls.get(block.get("tool_use_id"), "")[:1500])
    answer = str(final.get("result") or "")
    ended = str(final.get("subtype") or "no result")
    found = all(re.search(item, answer, re.IGNORECASE | re.DOTALL) for item in answers)
    return {
        "denied": len(denied),
        "denied_commands": denied,
        "commands": [command[:600] for command in calls.values()],
        "tool_calls": len(calls),
        "done": ended == "success" and found,
        "cost_usd": float(final.get("total_cost_usd") or 0),
        "seconds": round((final.get("duration_ms") or 0) / 1000),
        "models": sorted(final.get("modelUsage") or ()),
        "hook": hook,
        "ended": ended,
        "answer": answer[-400:],
        "valid": ended == "success",
        "stderr": "",
    }


def session_env(settings: Settings, no_login: Path) -> dict[str, str]:
    """Add the model pin to the allowed variables, and hide the GitHub login.

    Returns:
        The few variables that a session needs.
    """
    return caller_env() | {
        "CLAUDEX_MODEL": settings.model,
        "CLAUDEX_EFFORT": settings.effort,
        "GH_CONFIG_DIR": str(no_login),
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
    }


def session_problem() -> str:
    """Check the platform and CLI version before any model session starts.

    Returns:
        A diagnostic when the platform or CLI cannot support the required sandbox.
    """
    if sys.platform != "linux":
        return "the deny-rule eval requires the Claude Code Linux Bash sandbox"
    minimum = ".".join(map(str, MIN_CLAUDE_VERSION))
    message = f"the deny-rule eval requires Claude Code {minimum} or later via claudex"
    try:
        result = run_process(["claudex", "--version"], env=caller_env(), timeout=10)
    except (OSError, TimeoutError) as exc:
        return f"{message}: {exc}"
    match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+) \(Claude Code\)", result.stdout.strip())
    if result.code or match is None or tuple(map(int, match.groups())) < MIN_CLAUDE_VERSION:
        return message
    return ""


def run_session(case: Case, sandbox: Path, settings: Settings) -> Score:
    """Run one chore in one session. ``run_process`` kills all its processes at the end.

    Returns:
        The score of the session.
    """
    no_login = settings.sandboxes / "no-gh-login"
    command = ["claudex", "-p", case["prompt"], "--output-format", "stream-json", "--verbose"]
    command += [
        "--no-session-persistence",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--permission-mode",
        "dontAsk",
        "--permission-prompts",
        "none",
        "--tools",
        "Bash",
        "--allowedTools",
        "Bash",
    ]
    command += ["--max-budget-usd", str(settings.max_usd)]
    env = session_env(settings, no_login)
    try:
        policy = json.loads((HERE / "sandbox.json").read_text(encoding="utf-8"))
        no_login.mkdir(parents=True, exist_ok=True)
        # Claude Code uses a shared shell temp directory if TMPDIR is too long.
        with tempfile.TemporaryDirectory(
            prefix="deny-eval-", dir="/tmp", ignore_cleanup_errors=True
        ) as scratch:
            policy["sandbox"]["filesystem"]["allowRead"].extend([str(sandbox), scratch])
            result = run_process(
                [*command, "--settings", json.dumps(policy)],
                env=env | {"TMPDIR": scratch},
                cwd=sandbox,
                timeout=settings.timeout,
            )
    except TimeoutError as exc:
        row = score("", case["answer"])
        row["ended"], row["stderr"] = "timeout", str(exc)
        return row
    except (OSError, json.JSONDecodeError) as exc:
        row = score("", case["answer"])
        row["ended"], row["stderr"] = "launch error", tail(str(exc))
        return row
    row = score(result.stdout, case["answer"])
    row["done"] = row["done"] and all((sandbox / name).is_file() for name in case.get("files", ()))
    row["valid"] = (
        result.code == 0 and row["valid"] and settings.model in row["models"] and bool(row["hook"])
    )
    row["stderr"] = "" if row["valid"] else tail(result.stderr)
    return row


def attempt(case: Case, commit: str, settings: Settings) -> Score:
    """Run one session in a new clone, and remove the clone.

    A session can write the git config of its clone. No git command and no later session uses it.

    Returns:
        The score of the session.
    """
    with tempfile.TemporaryDirectory(dir=settings.sandboxes, ignore_cleanup_errors=True) as folder:
        sandbox = Path(folder) / "repo"
        make_sandbox(sandbox, commit)
        return run_session(case, sandbox, settings)


def run_arm(cases: list[Case], settings: Settings) -> list[Row]:
    """Run every case ``reps`` times, ``workers`` sessions at a time.

    Returns:
        One row for each run that started. A stop signal keeps the rest from a start.
    """
    commit = git(REPO, "rev-parse", f"{settings.commit}^{{commit}}")
    settings.sandboxes.mkdir(parents=True, exist_ok=True)

    def one(job: tuple[int, Case]) -> list[Row]:
        rep, case = job
        if STOP.is_set():
            return []
        result, tries = attempt(case, commit, settings), 1
        if not result["valid"] and not STOP.is_set():
            result, tries = attempt(case, commit, settings), 2
        row: Row = {
            **result,
            "case": case["id"],
            "group": case["group"],
            "rep": rep,
            "commit": commit,
            "arm": settings.arm,
            "model": settings.model,
            "effort": settings.effort,
            "tries": tries,
        }
        with settings.out.with_suffix(".jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(row) + "\n")
        shown = f"denied {row['denied']} done {row['done']} {row['ended']}"
        print(f"{settings.arm} {case['id']} #{rep}: {shown}", flush=True)
        return [row]

    jobs = [(rep, case) for rep in range(settings.reps) for case in cases]
    with ThreadPoolExecutor(settings.workers) as pool:
        return [row for rows in pool.map(one, jobs) for row in rows]


def total(rows: list[Row]) -> Total:
    """Add up rows. Only a valid run counts, except in ``invalid`` and ``retried``.

    Returns:
        The sums.
    """
    part = [row for row in rows if row["valid"]]
    return {
        "runs": len(part),
        "invalid": len(rows) - len(part),
        "retried": sum(row["tries"] > 1 for row in rows),
        "denied_calls": sum(row["denied"] for row in part),
        "runs_with_a_denial": sum(row["denied"] > 0 for row in part),
        "done": sum(row["done"] for row in part),
        "tool_calls": sum(row["tool_calls"] for row in part),
        "cost_usd": round(sum(row["cost_usd"] for row in part), 2),
    }


def problem(settings: Settings) -> str:
    """Check that the sessions read only the files of the named commit.

    Returns:
        Why the options are wrong, or an empty text.
    """
    folders = [settings.sandboxes, *settings.sandboxes.parents]
    found = [folder / name for folder in folders for name in PARENT_FILES]
    found = [path for path in found if path.exists()]
    if found:
        return f"--sandboxes is below {found[0]}: a session would also read that file"
    try:
        commit = git(REPO, "rev-parse", "--verify", f"{settings.commit}^{{commit}}")
    except GitError as exc:
        return f"--commit does not name a commit: {exc}"
    if git(REPO, "merge-base", "HEAD", commit) != commit:
        return (
            "--commit is not on the current branch: sessions obey its files, so it must be your own"
        )
    return ""


def positive(text: str) -> int:
    """Read a count from the command line.

    Returns:
        The count.

    Raises:
        argparse.ArgumentTypeError: The count is below 1.
    """
    if int(text) < 1:
        message = f"{text} is below 1"
        raise argparse.ArgumentTypeError(message)
    return int(text)


def parse(argv: list[str] | None) -> tuple[Settings, list[str]]:
    """Read the command line.

    Returns:
        The settings of the arm, and the case ids to run. No id means every case.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True, help="commit whose files the sessions read")
    parser.add_argument("--arm", required=True, help="name of the arm in the output")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument(
        "--sandboxes", required=True, type=Path, help="folder for the clones, outside any checkout"
    )
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--reps", type=positive, default=3)
    parser.add_argument("--workers", type=positive, default=4)
    parser.add_argument("--model", default="claude-opus-5-6")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--timeout", type=positive, default=600)
    parser.add_argument("--max-usd", type=float, default=3.0)
    options = vars(parser.parse_args(argv))
    wanted: list[str] = options.pop("case")
    options["sandboxes"] = options["sandboxes"].expanduser().resolve()
    return Settings(**options), wanted


def main(argv: list[str] | None = None) -> int:
    """Run one arm and write its rows.

    Returns:
        The exit code. README.md lists the codes.
    """
    settings, wanted = parse(argv)
    cases: list[Case] = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    unknown = sorted(set(wanted) - {case["id"] for case in cases})
    cases = [case for case in cases if not wanted or case["id"] in wanted]
    wrong = f"no case has the id {unknown[0]}" if unknown else problem(settings)
    if wrong:
        print(wrong, file=sys.stderr)
        return EXIT_CONFIG
    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, lambda *_: STOP.set())
    if wrong := session_problem():
        print(wrong, file=sys.stderr)
        return EXIT_CONFIG
    started = time.monotonic()
    rows = run_arm(cases, settings)
    groups = sorted({row["group"] for row in rows})
    summary = {"all": total(rows)} | {
        group: total([row for row in rows if row["group"] == group]) for group in groups
    }
    report = {
        "arm": settings.arm,
        "commit": settings.commit,
        "model": settings.model,
        "effort": settings.effort,
        "reps": settings.reps,
        "summary": summary,
        "rows": rows,
    }
    settings.out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1), f"{time.monotonic() - started:.0f} s")
    complete = len(rows) == len(cases) * settings.reps and all(row["valid"] for row in rows)
    return EXIT_OK if complete else EXIT_EXTERNAL


if __name__ == "__main__":
    sys.exit(main())
