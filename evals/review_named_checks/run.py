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
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple, NotRequired, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from subprocess import CompletedProcess

    RunOption = Path | dict[str, str] | str | float | bool | None

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "scripts" / "eval"))

_process = import_module("_durable_process")
_sandbox = import_module("_claude_skill_harness.sandbox")
SANDBOXED = _sandbox.SANDBOXED
fixture_files = import_module("_routing_fixtures").fixture_files
parse_stream = import_module("_claude_stream").parse_stream
require_version = import_module("_claude_skill_harness.workspace").require_version

SKILL = "src/claude/skills/review"
FLAGS = re.IGNORECASE | re.DOTALL
READ_TOOLS = "Read,Grep,Glob"
SHELL_TOOLS = "Bash"
CALL_TIMEOUT_SECONDS = 900
GIT_TIMEOUT_SECONDS = 60
READ_ONLY_SETTINGS = json.dumps({"permissions": {"blockReadsOutsideWorkingDirectories": True}})
CREDENTIALS = ("ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")
KEPT_ENV = ("PATH", "HOME", "USER", "LANG", "ANTHROPIC_BASE_URL", *CREDENTIALS)
FIXTURE_GIT = (
    "-c", "user.name=eval", "-c", "user.email=eval@example.invalid",
    "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}",
)  # fmt: skip


class Case(TypedDict):
    """The fields of one `cases.json` entry that the runner and its tests read."""

    id: str
    check: int
    axis: str
    packet: str
    must_match: list[str]
    must_not_match: list[str]
    repo: NotRequired[str]


class Record(TypedDict):
    """The result of one run: an `error`, or a grade."""

    id: str
    run: int
    error: NotRequired[str]
    passed: NotRequired[bool]
    failures: NotRequired[list[str]]


class CaseFolder(NamedTuple):
    """Where one run keeps its files. The reviewer sees only what is under `root`."""

    root: Path
    skill: Path
    scratch: Path
    repo: Path
    prompt: Path
    profile: Path
    stderr: Path

    @classmethod
    def under(cls, top: Path) -> CaseFolder:
        """Lay out one run in *top*.

        The config folder sits beside `root`, where the reviewer's shell can neither
        read nor write.

        Returns:
            The paths. Nothing is created.
        """
        root = top / "case"
        return cls(
            root=root,
            skill=root / "review",
            scratch=root / "tmp",
            repo=root / "repo",
            prompt=root / "system.md",
            profile=top / "profile",
            stderr=top / "stderr.txt",
        )


def grade(reply: str, must_match: list[str], must_not_match: list[str]) -> list[str]:
    """Match *reply* against the patterns of its case.

    Returns:
        The reasons the reply fails. An empty list is a pass.
    """
    missing = [f"missing: {p}" for p in must_match if not re.search(p, reply, FLAGS)]
    wrong = [f"forbidden: {p}" for p in must_not_match if re.search(p, reply, FLAGS)]
    return missing + wrong


def git(folder: Path, *args: str) -> str:
    """Run git in *folder*.

    A caller's `GIT_DIR` overrides the working directory, so a run that starts in a git
    hook could commit a fixture to the real repository. No `GIT_*` variable gets through.

    Returns:
        What git printed.

    Raises:
        RuntimeError: Git failed or ran too long.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    code, stdout, stderr, detail = _process.run_process(
        ["git", *args], folder, env, timeout=GIT_TIMEOUT_SECONDS
    )
    if code != 0:
        message = f"git {' '.join(args)}: {detail}: {stderr[:400]}"
        raise RuntimeError(message)
    return str(stdout)


def kept_env() -> dict[str, str]:
    """Pick the few variables the CLI needs.

    Returns:
        Those of `KEPT_ENV` that are set.
    """
    return {name: os.environ[name] for name in KEPT_ENV if name in os.environ}


def setup_problem() -> str:
    """Check that this machine can confine a case.

    Returns:
        Why it cannot, or an empty string.
    """
    if sys.platform != "linux":
        return "this eval needs the Claude Code Linux sandbox"
    if not any(os.environ.get(name) for name in CREDENTIALS):
        return f"this eval needs one of {', '.join(CREDENTIALS)}, not the stored login"
    try:
        require_version("claude", kept_env(), SANDBOXED.minimum)
    except RuntimeError as exc:
        wanted = ".".join(map(str, SANDBOXED.minimum))
        return f"this eval needs Claude Code {wanted} or later, see `claude --version`: {exc}"
    return ""


def resolve_arm(arm: str) -> str:
    """Look up the commit that *arm* names.

    Returns:
        The commit hash, or `worktree` unchanged.
    """
    if arm == "worktree":
        return arm
    return git(REPO, "rev-parse", "--verify", "--end-of-options", f"{arm}^{{commit}}").strip()


def export_skill(commit: str, target: Path) -> None:
    """Copy the review skill at *commit* (or the working tree) into *target*.

    The `data` filter of tarfile raises `tarfile.FilterError` when the skill holds a link
    that leaves its folder. The reviewer could read the file behind such a link.
    """
    target.mkdir(parents=True)
    packed = target.with_suffix(".tar")
    if commit == "worktree":
        with tarfile.open(packed, mode="w") as archive:
            archive.add(REPO / SKILL, arcname=".")
    else:
        git(REPO, "archive", "-o", str(packed), f"{commit}:{SKILL}")
    with tarfile.open(packed) as archive:
        archive.extractall(target, filter="data")


def make_repo(source: Path, target: Path) -> None:
    """Build a repository whose first commit is `base/` and whose second is `head/`."""
    target.mkdir(parents=True)
    git(target, *FIXTURE_GIT, "init", "-q", "-b", "main")
    for side in ("base", "head"):
        for name, path in fixture_files(source / side).items():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target / name)
        git(target, *FIXTURE_GIT, "add", "-A")
        git(target, *FIXTURE_GIT, "commit", "-q", "-m", side)


def changed_files(source: Path, tree: Path) -> list[str]:
    """Compare *tree* with the files that `make_repo` committed from *source*.

    The reviewer's shell can write `tree/.git`, and git runs commands that a
    repository's config names. So this reads the files and never runs git there.

    Returns:
        The committed files that *tree* no longer holds as they were.
    """
    expected = {
        name: path.read_bytes()
        for side in ("base", "head")
        for name, path in fixture_files(source / side).items()
    }
    # `tree` itself can be a link by now, so only its parent is resolved.
    top = tree.parent.resolve() / tree.name
    return [
        name
        for name, content in expected.items()
        if (tree / name).resolve() != top / name
        or not (tree / name).is_file()
        or (tree / name).read_bytes() != content
    ]


def shell_settings(root: Path) -> str:
    """Open the shared sandbox policy for reads and writes under *root* only.

    Returns:
        The settings as JSON text.
    """
    policy = json.loads(SANDBOXED.settings)
    files = policy["sandbox"]["filesystem"]
    files["allowRead"].append(str(root))
    files["allowWrite"] = [str(root)]
    return json.dumps(policy)


def system_prompt(skill: Path, axis: str) -> str:
    """Read the prompt file for *axis*.

    Returns:
        The prompt, with the location of the skill copy at its end.
    """
    name = "SKILL.md" if axis == "report" else f"references/{axis}.md"
    return f"{(skill / name).read_text(encoding='utf-8')}\n\nThe review skill is at {skill}.\n"


def send_packet(
    packet: str, transcript: Path, stderr: Path
) -> Callable[..., CompletedProcess[str]]:
    """Build a runner for `run_process` that sends *packet* on stdin and writes to files.

    The output goes straight to disk, so a run that times out keeps what it had. The
    process stays in the session of this runner, so Ctrl+C also stops the paid call.

    Returns:
        The runner.
    """

    def _run(argv: list[str], **options: RunOption) -> CompletedProcess[str]:
        kept = {k: v for k, v in options.items() if k not in {"stdin", "capture_output"}}
        with (
            transcript.open("w", encoding="utf-8") as output,
            stderr.open("w", encoding="utf-8") as errors,
        ):
            kept |= {"start_new_session": False}
            done = _process.OWN_SESSION(argv, input=packet, stdout=output, stderr=errors, **kept)
        return cast("CompletedProcess[str]", done)

    return _run


def ask(case: Case, folder: CaseFolder, model: str, transcript: Path) -> str:
    """Send *case* to a fresh CLI process and save its *transcript*.

    Returns:
        The reply.

    Raises:
        RuntimeError: The process failed or gave no reply that can be graded.
    """
    cwd, tools, settings = folder.skill, READ_TOOLS, READ_ONLY_SETTINGS
    if "repo" in case:
        cwd, tools, settings = folder.repo, SHELL_TOOLS, shell_settings(folder.root)
    folder.prompt.write_text(system_prompt(folder.skill, case["axis"]), encoding="utf-8")
    command = [
        "claude", "-p", "--safe-mode", "--model", model, "--setting-sources", "",
        "--settings", settings, "--permission-mode", "dontAsk",
        "--strict-mcp-config", "--disable-slash-commands", "--tools", tools,
        "--allowedTools", tools, "--add-dir", str(folder.root),
        "--system-prompt-file", str(folder.prompt), "--output-format", "stream-json", "--verbose",
    ]  # fmt: skip
    env = kept_env() | {"TMPDIR": str(folder.scratch), "CLAUDE_CONFIG_DIR": str(folder.profile)}
    runner = send_packet(f"CONTEXT_MODE: full\n\n{case['packet']}", transcript, folder.stderr)
    _, _, _, crash = _process.run_process(
        command, cwd, env, runner=runner, timeout=CALL_TIMEOUT_SECONDS
    )
    facts = parse_stream(transcript.read_text(encoding="utf-8", errors="replace"))
    problem = facts.failure or facts.limit_hit or ("" if facts.final_text else "empty reply")
    if crash or problem:
        stderr = folder.stderr.read_text(encoding="utf-8", errors="replace")
        causes = (crash, problem, facts.final_text[-400:], stderr[-400:].strip())
        message = f"claude: {'; '.join(cause for cause in causes if cause)}"
        raise RuntimeError(message)
    return str(facts.final_text)


def review(case: Case, top: Path, model: str, out: Path, stem: str) -> list[str]:
    """Build the files of one run in *top*, ask the reviewer, and grade the reply.

    Returns:
        The reasons the run fails. An empty list is a pass.
    """
    folder = CaseFolder.under(top)
    shutil.copytree(out / "skill", folder.skill)
    folder.scratch.mkdir()
    folder.profile.mkdir()
    if "repo" in case:
        make_repo(REPO / case["repo"], folder.repo)
    reply = ask(case, folder, model, out / f"{stem}.jsonl")
    (out / f"{stem}.md").write_text(reply, encoding="utf-8")
    failures = grade(reply, case["must_match"], case["must_not_match"])
    changed = changed_files(REPO / case["repo"], folder.repo) if "repo" in case else []
    if changed:
        failures.append(f"reviewed tree left changed: {', '.join(changed)}")
    return failures


def run_case(case: Case, run: int, model: str, out: Path) -> Record:
    """Run one case once.

    Returns:
        Its graded record, or a record with an `error`.
    """
    stem = f"{case['id']}.{run}"
    try:
        # The CLI swaps a long TMPDIR for a folder that it shares with other sessions.
        with tempfile.TemporaryDirectory(prefix="named-check-", dir=_sandbox.TEMP_ROOT) as top:
            failures = review(case, Path(top), model, out, stem)
    except (OSError, RuntimeError, ValueError) as exc:
        error = f"{type(exc).__name__}: {exc}"
        print(f"{stem}: error: {error}", file=sys.stderr, flush=True)
        return {"id": case["id"], "run": run, "error": error}
    print(f"{stem}: {'fail' if failures else 'pass'}", file=sys.stderr, flush=True)
    return {"id": case["id"], "run": run, "passed": not failures, "failures": failures}


def print_scores(cases: list[Case], records: list[Record]) -> None:
    """Print one score line for each case."""
    for case in cases:
        mine = [r for r in records if r["id"] == case["id"]]
        passed = sum(1 for r in mine if r.get("passed"))
        errors = sum(1 for r in mine if "error" in r)
        print(f"{case['id']:36} {passed}/{len(mine)}" + (f" errors={errors}" if errors else ""))


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse and check the arguments; exit 2 on a bad one.

    Returns:
        The arguments, with `out` as an absolute path.
    """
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
    """Run the selected cases and write `summary.json` plus every transcript.

    Returns:
        The exit code.
    """
    args = parse_args(argv)
    cases: list[Case] = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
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
    except (OSError, RuntimeError, tarfile.TarError) as exc:
        print(f"cannot export --arm {args.arm!r}: {exc}", file=sys.stderr)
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
