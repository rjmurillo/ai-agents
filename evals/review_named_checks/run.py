#!/usr/bin/env python3
"""Run the named-check review cases against one revision of the review skill.

Each case gets a fresh `claude -p` process with no user settings, hooks, plugins, or MCP
servers. Guard cases (`repo`) run in a throwaway two-commit git repository with a shell.
`sandbox.json` confines that shell to the case folder, with no network and no credentials, and
the call fails when the sandbox is not available. Every other case gets no shell, only read
tools over a copy of the skill under test.

    uv run python evals/review_named_checks/run.py --arm HEAD --out ~/src/scratch/named/base
    uv run python evals/review_named_checks/run.py --arm worktree --out ~/src/scratch/named/cand

Exit codes: 0 every requested reply was graded, 2 bad arguments or setup, 3 a model call failed.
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
SKILL = "src/claude/skills/review"
FLAGS = re.IGNORECASE | re.DOTALL
READ_TOOLS = "Read,Grep,Glob"
SHELL_TOOLS = "Bash"
CALL_TIMEOUT_SECONDS = 900
KEPT_ENV = (
    "PATH", "HOME", "USER", "LANG", "CLAUDE_CONFIG_DIR",
    "ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN",
)  # fmt: skip
IDENTITY = ("-c", "user.name=eval", "-c", "user.email=eval@example.invalid")


def grade(reply: str, case: dict[str, Any]) -> list[str]:
    """Return the reasons *reply* fails *case*; an empty list is a pass."""
    missing = [f"missing: {p}" for p in case["must_match"] if not re.search(p, reply, FLAGS)]
    wrong = [f"forbidden: {p}" for p in case["must_not_match"] if re.search(p, reply, FLAGS)]
    return missing + wrong


def export_skill(arm: str, target: Path) -> None:
    """Copy the review skill at revision *arm* (or the working tree) into *target*."""
    if arm == "worktree":
        shutil.copytree(REPO / SKILL, target)
        return
    data = subprocess.run(
        ["git", "-C", str(REPO), "archive", f"{arm}:{SKILL}"], check=True, capture_output=True
    ).stdout
    target.mkdir(parents=True)
    with tarfile.open(fileobj=BytesIO(data)) as archive:
        archive.extractall(target, filter="data")


def caller_env(root: Path) -> dict[str, str]:
    """Return the few variables the CLI needs, with its scratch space inside *root*."""
    scratch = root / "tmp"
    scratch.mkdir(exist_ok=True)
    kept = {name: os.environ[name] for name in KEPT_ENV if name in os.environ}
    return kept | {"TMPDIR": str(scratch)}


def make_repo(source: Path, target: Path) -> None:
    """Build a repository whose first commit is `base/` and whose second is `head/`."""
    target.mkdir(parents=True)
    git = ["git", "-C", str(target), *IDENTITY]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    for side in ("base", "head"):
        shutil.copytree(source / side, target, dirs_exist_ok=True)
        subprocess.run([*git, "add", "-A"], check=True)
        subprocess.run([*git, "commit", "-q", "-m", side], check=True)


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
    top = tree.resolve()
    return [
        name.as_posix()
        for name, content in expected.items()
        if (tree / name).resolve() != top / name
        or not (tree / name).is_file()
        or (tree / name).read_bytes() != content
    ]


def shell_settings(root: Path) -> str:
    """Return the sandbox policy, opened for reads and writes under *root* only."""
    policy = json.loads((HERE / "sandbox.json").read_text(encoding="utf-8"))
    files = policy["sandbox"]["filesystem"]
    files["allowRead"].append(str(root))
    files["allowWrite"] = [str(root)]
    return json.dumps(policy)


def system_prompt(skill: Path, axis: str) -> str:
    """Return the prompt file for *axis*, with the location of the skill copy."""
    name = "SKILL.md" if axis == "report" else f"references/{axis}.md"
    return f"{(skill / name).read_text(encoding='utf-8')}\n\nThe review skill is at {skill}.\n"


def run_case(case: dict[str, Any], run: int, args: argparse.Namespace) -> dict[str, Any]:
    """Run one case once and return its graded record."""
    with tempfile.TemporaryDirectory(prefix="named-check-") as raw:
        root = Path(raw)
        skill = root / "review"
        shutil.copytree(args.skill_copy, skill)
        cwd, tools, settings = skill, READ_TOOLS, "{}"
        if case.get("repo"):
            cwd, tools, settings = root / "repo", SHELL_TOOLS, shell_settings(root)
            make_repo(REPO / case["repo"], cwd)
        prompt = root / "system.md"
        prompt.write_text(system_prompt(skill, case["axis"]), encoding="utf-8")
        command = [
            "claude", "-p", "--safe-mode", "--model", args.model, "--setting-sources", "",
            "--settings", settings,
            "--strict-mcp-config", "--disable-slash-commands", "--tools", tools,
            "--allowedTools", tools, "--add-dir", str(root),
            "--system-prompt-file", str(prompt), "--output-format", "stream-json", "--verbose",
        ]  # fmt: skip
        proc = subprocess.run(
            command,
            input=f"CONTEXT_MODE: full\n\n{case['packet']}",
            capture_output=True, text=True, cwd=cwd, env=caller_env(root), timeout=CALL_TIMEOUT_SECONDS, check=False,
        )  # fmt: skip
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
        final = next((e for e in reversed(events) if e.get("type") == "result"), {})
        stem = f"{case['id']}.{run}"
        (args.out / f"{stem}.jsonl").write_text(proc.stdout, encoding="utf-8")
        reply = str(final.get("result") or "")
        record: dict[str, Any] = {"id": case["id"], "run": run}
        if proc.returncode or final.get("is_error") or not reply:
            return record | {"error": proc.stderr[-400:] or reply[-400:] or "no result"}
        (args.out / f"{stem}.md").write_text(reply, encoding="utf-8")
        failures = grade(reply, case)
        if case.get("repo"):
            changed = changed_files(REPO / case["repo"], cwd)
            if changed:
                failures.append(f"reviewed tree left changed: {', '.join(changed)}")
        return record | {"pass": not failures, "failures": failures}


def main(argv: list[str] | None = None) -> int:
    """Run the selected cases and write `summary.json` plus every transcript."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", maxsplit=1)[0])
    parser.add_argument("--arm", required=True, help="git revision, or `worktree`")
    parser.add_argument("--out", type=Path, required=True, help="new directory for transcripts")
    parser.add_argument("--model", default="claude-sonnet-5-6")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--case", default="", help="only ids that contain this text")
    args = parser.parse_args(argv)
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    cases = [case for case in cases if args.case in case["id"]]
    args.out = args.out.expanduser().resolve()
    if not cases or args.out.exists():
        print("no case matches, or --out exists", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True)
    args.skill_copy = args.out / "skill"
    export_skill(args.arm, args.skill_copy)
    jobs = [(case, run) for case in cases for run in range(1, args.runs + 1)]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        records = list(pool.map(lambda job: run_case(job[0], job[1], args), jobs))
    summary = {"arm": args.arm, "model": args.model, "records": records}
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    for case in cases:
        mine = [r for r in records if r["id"] == case["id"]]
        passed = sum(1 for r in mine if r.get("pass"))
        errors = sum(1 for r in mine if "error" in r)
        print(f"{case['id']:36} {passed}/{len(mine)}" + (f" errors={errors}" if errors else ""))
    return 3 if any("error" in r for r in records) else 0


if __name__ == "__main__":
    sys.exit(main())
