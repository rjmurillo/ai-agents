#!/usr/bin/env python3
"""Run the named-check review cases against one revision of the review skill.

Each case gets a fresh `claude -p` process with no user settings, hooks, plugins, or MCP
servers. Guard cases (`repo`) run in a throwaway two-commit git repository with a shell. The
sandbox policy of the shared Claude harness confines that shell to the case folder, with no
network and no credentials, and the call fails when the sandbox is not available. Every other
case gets no shell, only read tools over a copy of the skill under test, and those cannot read
outside the case folder. Each process gets an empty config folder, so the login comes from an
environment variable.

    uv run python evals/review_named_checks/run.py --arm HEAD --out ~/src/scratch/named/base
    uv run python evals/review_named_checks/run.py --arm worktree --out ~/src/scratch/named/cand

Exit codes: 0 every requested reply was graded, 2 bad arguments or setup, 3 a run did not finish.
A run that does not finish leaves an `error` record, and `summary.json` still holds the others.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts" / "eval"))

from _claude_skill_harness.sandbox import SANDBOXED  # noqa: E402
from _claude_stream import parse_stream  # noqa: E402

SKILL = "src/claude/skills/review"
FLAGS = re.IGNORECASE | re.DOTALL
READ_TOOLS = "Read,Grep,Glob"
SHELL_TOOLS = "Bash"
CALL_TIMEOUT_SECONDS = 900
GIT_TIMEOUT_SECONDS = 60
VERSION_TIMEOUT_SECONDS = 30
READ_ONLY_SETTINGS = json.dumps({"permissions": {"blockReadsOutsideWorkingDirectories": True}})
CREDENTIALS = ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
KEPT_ENV = ("PATH", "HOME", "USER", "LANG", "ANTHROPIC_BASE_URL", *CREDENTIALS)
FIXTURE_GIT = (
    "-c", "user.name=eval", "-c", "user.email=eval@example.invalid",
    "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}",
)  # fmt: skip


def grade(reply: str, case: dict[str, Any]) -> list[str]:
    """Return the reasons *reply* fails *case*; an empty list is a pass."""
    missing = [f"missing: {p}" for p in case["must_match"] if not re.search(p, reply, FLAGS)]
    wrong = [f"forbidden: {p}" for p in case["must_not_match"] if re.search(p, reply, FLAGS)]
    return missing + wrong


def git(folder: Path, *args: str) -> bytes:
    """Run git in *folder* and return its output; raise when it fails or hangs.

    A caller's `GIT_DIR` overrides `-C`, so a run that starts in a git hook could
    commit a fixture to the real repository. No `GIT_*` variable gets through.
    """
    done = subprocess.run(
        ["git", "-C", str(folder), *args],
        env={name: value for name, value in os.environ.items() if not name.startswith("GIT_")},
        check=True, capture_output=True, timeout=GIT_TIMEOUT_SECONDS,
    )  # fmt: skip
    return done.stdout


def failure_text(error: Exception) -> str:
    """Return the cause of *error*, with the stderr of a failed command."""
    stderr = getattr(error, "stderr", None) or b""
    detail = stderr if isinstance(stderr, str) else stderr.decode("utf-8", "replace")
    return f"{type(error).__name__}: {error} {detail[-400:]}".strip()


def setup_problem() -> str:
    """Return why this machine cannot confine a case, or an empty string."""
    if sys.platform != "linux":
        return "this eval needs the Claude Code Linux sandbox"
    if not any(os.environ.get(name) for name in CREDENTIALS):
        return f"this eval needs one of {', '.join(CREDENTIALS)}, not the stored login"
    wanted = ".".join(map(str, SANDBOXED.minimum))
    try:
        done = subprocess.run(
            ["claude", "--version"], capture_output=True, encoding="utf-8", errors="replace",
            timeout=VERSION_TIMEOUT_SECONDS, check=False,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"this eval needs Claude Code {wanted} or later: {exc}"
    found = re.match(r"(\d+)\.(\d+)\.(\d+)", done.stdout)
    if done.returncode or not found or tuple(map(int, found.groups())) < SANDBOXED.minimum:
        return f"this eval needs Claude Code {wanted} or later, not {done.stdout.strip()!r}"
    return ""


def resolve_arm(arm: str) -> str:
    """Return the commit that *arm* names, or `worktree` unchanged."""
    if arm == "worktree":
        return arm
    commit = f"{arm}^{{commit}}"
    return git(REPO, "rev-parse", "--verify", "--end-of-options", commit).decode().strip()


def export_skill(commit: str, target: Path) -> None:
    """Copy the review skill at *commit* (or the working tree) into *target*.

    Raises:
        tarfile.FilterError: The skill holds a link that leaves its folder. The reviewer
            could read the file behind it.
    """
    data = BytesIO()
    if commit == "worktree":
        with tarfile.open(fileobj=data, mode="w") as archive:
            archive.add(REPO / SKILL, arcname=".")
    else:
        data.write(git(REPO, "archive", f"{commit}:{SKILL}"))
    data.seek(0)
    target.mkdir(parents=True)
    with tarfile.open(fileobj=data) as archive:
        archive.extractall(target, filter="data")


def caller_env(scratch: Path, profile: Path) -> dict[str, str]:
    """Return the few variables the CLI needs, with its temp and config folders."""
    kept = {name: os.environ[name] for name in KEPT_ENV if name in os.environ}
    return kept | {"TMPDIR": str(scratch), "CLAUDE_CONFIG_DIR": str(profile)}


def make_repo(source: Path, target: Path) -> None:
    """Build a repository whose first commit is `base/` and whose second is `head/`."""
    target.mkdir(parents=True)
    git(target, *FIXTURE_GIT, "init", "-q", "-b", "main")
    for side in ("base", "head"):
        shutil.copytree(source / side, target, dirs_exist_ok=True)
        git(target, *FIXTURE_GIT, "add", "-A")
        git(target, *FIXTURE_GIT, "commit", "-q", "-m", side)


def changed_files(source: Path, tree: Path) -> list[str]:
    """Return committed files of *source* that *tree* no longer holds as they were.

    The reviewer's shell can write `tree/.git`, and git runs commands that a
    repository's config names. So this reads the files and never runs git there.
    """
    expected = {
        path.relative_to(source / side): path.read_bytes()
        for side in ("base", "head")
        for path in sorted((source / side).rglob("*"))
        if path.is_file()
    }
    # `tree` itself can be a link by now, so only its parent is resolved.
    top = tree.parent.resolve() / tree.name
    return [
        name.as_posix()
        for name, content in expected.items()
        if (tree / name).resolve() != top / name
        or not (tree / name).is_file()
        or (tree / name).read_bytes() != content
    ]


def shell_settings(root: Path) -> str:
    """Return the shared sandbox policy, opened for reads and writes under *root* only."""
    policy = json.loads(SANDBOXED.settings)
    files = policy["sandbox"]["filesystem"]
    files["allowRead"].append(str(root))
    files["allowWrite"] = [str(root)]
    return json.dumps(policy)


def system_prompt(skill: Path, axis: str) -> str:
    """Return the prompt file for *axis*, with the location of the skill copy."""
    name = "SKILL.md" if axis == "report" else f"references/{axis}.md"
    return f"{(skill / name).read_text(encoding='utf-8')}\n\nThe review skill is at {skill}.\n"


def ask(case: dict[str, Any], folder: Path, model: str, transcript: Path) -> str:
    """Send *case* to a fresh CLI process, save its *transcript*, return the reply.

    The reviewer sees only `folder/case`. The config folder sits beside it, where the
    reviewer's shell can neither read nor write.

    Raises:
        RuntimeError: The process failed or gave no reply that can be graded.
    """
    root = folder / "case"
    skill = root / "review"
    env = caller_env(root / "tmp", folder / "profile")
    cwd, tools, settings = skill, READ_TOOLS, READ_ONLY_SETTINGS
    if case.get("repo"):
        cwd, tools, settings = root / "repo", SHELL_TOOLS, shell_settings(root)
    prompt = root / "system.md"
    prompt.write_text(system_prompt(skill, case["axis"]), encoding="utf-8")
    command = [
        "claude", "-p", "--safe-mode", "--model", model, "--setting-sources", "",
        "--settings", settings, "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--disable-slash-commands", "--tools", tools,
        "--allowedTools", tools, "--add-dir", str(root),
        "--system-prompt-file", str(prompt), "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    # The transcript goes straight to disk, so a run that times out keeps what it had.
    with transcript.open("w", encoding="utf-8") as sink:
        done = subprocess.run(
            command,
            input=f"CONTEXT_MODE: full\n\n{case['packet']}",
            stdout=sink, stderr=subprocess.PIPE, encoding="utf-8", errors="replace",
            cwd=cwd, env=env, timeout=CALL_TIMEOUT_SECONDS, check=False,
        )  # fmt: skip
    facts = parse_stream(transcript.read_text(encoding="utf-8", errors="replace"))
    problem = facts.failure or facts.limit_hit or ("" if facts.final_text else "empty reply")
    if done.returncode or problem:
        causes = (problem, facts.final_text[-400:], done.stderr[-400:].strip())
        detail = "; ".join(cause for cause in causes if cause)
        raise RuntimeError(f"claude exited {done.returncode}: {detail}")
    reply: str = facts.final_text
    return reply


def run_case(case: dict[str, Any], run: int, model: str, out: Path) -> dict[str, Any]:
    """Run one case once and return its graded record, or a record with an `error`."""
    record: dict[str, Any] = {"id": case["id"], "run": run}
    stem = f"{case['id']}.{run}"
    try:
        # The CLI swaps a long TMPDIR for a folder that it shares with other sessions.
        with tempfile.TemporaryDirectory(prefix="named-check-", dir="/tmp") as raw:
            folder = Path(raw)
            root = folder / "case"
            shutil.copytree(out / "skill", root / "review")
            (root / "tmp").mkdir()
            (folder / "profile").mkdir()
            if case.get("repo"):
                make_repo(REPO / case["repo"], root / "repo")
            reply = ask(case, folder, model, out / f"{stem}.jsonl")
            (out / f"{stem}.md").write_text(reply, encoding="utf-8")
            failures = grade(reply, case)
            if case.get("repo"):
                changed = changed_files(REPO / case["repo"], root / "repo")
                if changed:
                    failures.append(f"reviewed tree left changed: {', '.join(changed)}")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        record["error"] = failure_text(exc)
        print(f"{stem}: error: {record['error']}", file=sys.stderr, flush=True)
        return record
    print(f"{stem}: {'fail' if failures else 'pass'}", file=sys.stderr, flush=True)
    return record | {"pass": not failures, "failures": failures}


def print_scores(cases: list[dict[str, Any]], records: list[dict[str, Any]]) -> None:
    """Print one score line for each case."""
    for case in cases:
        mine = [r for r in records if r["id"] == case["id"]]
        passed = sum(1 for r in mine if r.get("pass"))
        errors = sum(1 for r in mine if "error" in r)
        print(f"{case['id']:36} {passed}/{len(mine)}" + (f" errors={errors}" if errors else ""))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Return the checked arguments; exit 2 on a bad one."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--arm", required=True, help="git revision, or `worktree`")
    parser.add_argument("--out", type=Path, required=True, help="new directory for transcripts")
    parser.add_argument("--model", default="claude-sonnet-5-6")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--case", default="", help="only ids that contain this text")
    args = parser.parse_args(argv)
    if min(args.runs, args.jobs) < 1:
        parser.error("--runs and --jobs must be 1 or more")
    args.out = args.out.expanduser().resolve()
    if args.out.exists():
        parser.error(f"--out exists: {args.out}")
    return args


def main(argv: list[str] | None = None) -> int:
    """Run the selected cases and write `summary.json` plus every transcript."""
    args = parse_args(argv)
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    cases = [case for case in cases if args.case in case["id"]]
    problem = setup_problem() if cases else f"no case id contains {args.case!r}"
    if problem:
        print(problem, file=sys.stderr)
        return 2
    try:
        commit = resolve_arm(args.arm)
        # `--out` must be new, so a failed export must not create it.
        with tempfile.TemporaryDirectory(prefix="named-check-") as raw:
            export_skill(commit, Path(raw) / "skill")
            shutil.copytree(Path(raw) / "skill", args.out / "skill")
    except (OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        print(f"cannot export --arm {args.arm!r}: {failure_text(exc)}", file=sys.stderr)
        return 2
    jobs = [(case, run) for case in cases for run in range(1, args.runs + 1)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        records = list(pool.map(lambda job: run_case(job[0], job[1], args.model, args.out), jobs))
    summary = {"arm": args.arm, "commit": commit, "model": args.model, "records": records}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print_scores(cases, records)
    return 3 if any("error" in r for r in records) else 0


if __name__ == "__main__":
    sys.exit(main())
