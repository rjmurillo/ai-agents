#!/usr/bin/env python3
"""Run converted agent cases through `claude plugin eval`, one agent per scratch root.

The host selects the main-thread agent from the plugin root `settings.json` key `agent`, so each
root stages one agent's cases and writes that file. Calling `evals/skills/run.py` `run_pass`
keeps the cost ceiling, `--no-publish`, and the ledger logic in one place.

    python3 evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
        --max-cost-usd 1.00 --judge-model haiku --stage 0 --kind trust --dry-run
    python3 evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 ...

The cost line goes to `evals/agents/ledger.jsonl`, labeled `agent:<name>`. A paid pass (no
`--dry-run`) needs an owner read (`owner_read_refusal`). Host flags go after `--`.

A healthy `--trust` pass makes the host exit 1, because the known-bad case must fail. So the
`--trust` exit code comes from `<out>/result.json`: 0 when the oracle scores 1 and the known-bad
case scores 0, 1 for other scores, 3 when the file is missing or partial. The runner reads the
file first for the cost, so a file that is not JSON stops the runner with a traceback before
this check. A `--trust` pass refuses an `--out` that already holds `result.json`, because the
check must read the file of this pass. An `--agent` pass has no such check: its exit code is the
host result, and it does not prove the host selected the agent. A host timeout exits 3 on both
passes and reads no result file; the runner logs the ceiling, as the spend is unknown.

Write `--out` and `--dry-run` in full. The runner accepts a unique prefix of an option name, but
this wrapper reads `--out`, `--dry-run`, and `--skill` by full name, so it refuses a prefix of
these three (exit 2). It also refuses `--skill`, because it sets that ledger label.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
SKILLOPT_SCRIPTS = REPO / "src" / "claude" / "skills" / "skillopt" / "scripts"
VALIDATION = REPO / "scripts" / "validation"
TRUST_AGENT = "zz-probe"
TRUST_ORACLE = "trust.oracle"
TRUST_KNOWN_BAD = "trust.known-bad"
EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_CONFIG = 2
EXIT_EXTERNAL = 3
_AGENT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
# The runner options that `main` reads before it calls the runner.
_PEEKED = ("--out", "--dry-run", "--skill")


class _SkillsRunner(Protocol):
    """The part of `evals/skills/run.py` this wrapper uses."""

    REPO: Path

    run_pass: Callable[..., tuple[int, str | None]]

    def build_root(
        self, repo: Path, work: Path, cases: Path | None = None, only: list[str] | None = None
    ) -> Path: ...


def _skills_run() -> _SkillsRunner:
    """Load `evals/skills/run.py` as a module.

    Returns:
        The loaded skills runner module.

    Raises:
        ImportError: The runner file has no import spec.
    """
    path = CASES.parent / "skills" / "run.py"
    spec = importlib.util.spec_from_file_location("skills_run", path)
    if not (spec and spec.loader):
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast("_SkillsRunner", module)


def _stage_root(repo: Path, work: Path, cases: Path, agent: str, only: list[str] | None) -> Path:
    """Build the scratch root from *cases* with the skills builder, then select *agent*.

    `build_root` in `evals/skills/run.py` owns the out-path guard and the `only` prune.

    Returns:
        The scratch root.

    Raises:
        ValueError: The scratch root already exists.
    """
    # The shared builder raises `SkillOptError` here, which the runner does not report as a
    # config error. This check gives the documented exit code 2.
    if (work / "root").exists():
        msg = f"{work / 'root'} exists; pass a new --out"
        raise ValueError(msg)
    root: Path = _skills_run().build_root(repo, work, cases=cases, only=only)
    settings = root / "settings.json"
    data = json.loads(settings.read_text(encoding="utf-8")) if settings.is_file() else {}
    data["agent"] = agent
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return root


def build_agent_root(repo: Path, work: Path, agent: str, only: list[str] | None = None) -> Path:
    """Scratch root with the plugin, only *agent*'s cases, and `agent` set in `settings.json`.

    Cases land at `<root>/evals/<agent>/<case-id>/`; `only` entries use that `<agent>/<case-id>`.

    Returns:
        The scratch root.

    Raises:
        ValueError: The name is not a plain file name, or the agent file or the agent's case
            directory is missing.
    """
    if not _AGENT_NAME.fullmatch(agent):
        msg = f"bad agent name {agent!r}"
        raise ValueError(msg)
    if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file():
        msg = f"no agent file src/claude/agents/{agent}.md"
        raise ValueError(msg)
    source = repo / "evals" / "agents" / agent
    if not source.is_dir():
        msg = f"no case directory evals/agents/{agent}"
        raise ValueError(msg)
    with tempfile.TemporaryDirectory() as holder:
        cases = Path(holder) / "cases"
        shutil.copytree(source, cases / agent)
        return _stage_root(repo, work, cases, agent, only)


def build_trust_root(repo: Path, work: Path, only: list[str] | None = None) -> Path:
    """Scratch root with the trust cases and the probe agent selected in `settings.json`.

    Returns:
        The scratch root.
    """
    trust = repo / "evals" / "agents" / "_trust"
    root = _stage_root(repo, work, trust / "cases", TRUST_AGENT, only)
    (root / "agents").mkdir(exist_ok=True)
    shutil.copy2(trust / "agents" / f"{TRUST_AGENT}.md", root / "agents" / f"{TRUST_AGENT}.md")
    return root


def trust_exit(result_path: Path) -> int:
    """Turn the result file of a `--trust` pass into an exit code.

    The check is `oracle_check` from the skillopt skill: the oracle case must score 1 and the
    known-bad case 0 on the grader pass flags. A pass that ran one of the two cases is not healthy.

    Returns:
        0 for a healthy pass, 1 for other scores, 3 when the file is missing, unreadable, or
        partial.
    """
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"trust: cannot read {result_path}: {exc}", file=sys.stderr)
        return EXIT_EXTERNAL
    if not isinstance(result, dict) or result.get("partial"):
        print(f"trust: {result_path} is partial or not an object", file=sys.stderr)
        return EXIT_EXTERNAL
    cases = [c for c in result.get("cases") or [] if isinstance(c, dict)]
    if str(SKILLOPT_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SKILLOPT_SCRIPTS))
    check = importlib.import_module("_skillopt_trust").oracle_check(
        {"cases": [c for c in cases if c.get("name") == TRUST_ORACLE]},
        {"cases": [c for c in cases if c.get("name") == TRUST_KNOWN_BAD]},
    )
    print(f"trust: oracle={check['oracle']} known_bad={check['known_bad']} ok={check['ok']}")
    return EXIT_OK if check["ok"] else EXIT_FAILURE


OWNER_READ_FILE = "owner-read.json"
LEDGER_FILE = "ledger.jsonl"
# The bound paths of the owner read (ADR-057 Amendment 2026-12-01 item 6): the prompt and the
# graders of every verdict case of an agent whose name does not start with an underscore.
_BOUND = re.compile(r"evals/agents/[^_/][^/]*/verdict-[^/]+/(?:prompt\.md|graders/[^/]+\.md)")
_TRUST_PREFIX = "evals/agents/_trust/"
_GUARDED = ("evals/agents", "src/claude", ".claude/skills")
# The runner appends to this file on every pass, so it cannot count as an uncommitted change.
_LEDGER_PATH = f"evals/agents/{LEDGER_FILE}"


def _gate_git() -> ModuleType:
    """Load the `skill_rewrite_skills` module of the rewrite gate, which holds the `Git` reader.

    That module imports PyYAML. Under an interpreter without it, the guard must refuse the pass
    with a reason (exit 2), not stop with a traceback.

    Returns:
        The module.

    Raises:
        ValueError: The module or one of its imports cannot load.
    """
    if str(VALIDATION) not in sys.path:
        sys.path.insert(0, str(VALIDATION))
    try:
        return importlib.import_module("skill_rewrite_skills")
    except ImportError as exc:
        msg = f"the rewrite gate cannot load ({exc}); run the runner with `uv run python`"
        raise ValueError(msg) from exc


def _git(repo: Path, *args: str, stdin: str = "") -> str:
    """Run one git command in *repo* through the `Git` reader of the rewrite gate.

    Returns:
        The standard output.

    Raises:
        ValueError: The gate cannot load, or git cannot start, times out, or exits non-zero.
    """
    skills = _gate_git()
    try:
        return str(skills.Git(repo).text(*args, stdin=stdin.encode("utf-8") if stdin else None))
    except skills.GitError as exc:
        raise ValueError(str(exc)) from exc


def read_hash(repo: Path, ref: str = "HEAD", *, trust: bool = False) -> tuple[str, int]:
    """Hash the `git ls-tree -r <ref> -- evals/agents` rows the owner read, and count them.

    The rows are the bound paths of every agent (`_BOUND`), or every path under
    `evals/agents/_trust/` for the trust read. The hash is `git hash-object --stdin` over those
    rows, one per line, as `ls-tree` prints them.

    Returns:
        The hash and the number of rows.
    """
    rows = []
    for row in _git(repo, "ls-tree", "-r", ref, "--", "evals/agents").splitlines():
        path = row.partition("\t")[2]
        if path.startswith(_TRUST_PREFIX) if trust else _BOUND.fullmatch(path):
            rows.append(row + "\n")
    return _git(repo, "hash-object", "--stdin", stdin="".join(rows)).strip(), len(rows)


def _owner_read_problem(repo: Path, *, trust: bool) -> str:
    """Compare the recorded owner read with the tree at HEAD.

    Returns:
        The reason the recorded owner read does not cover HEAD, or an empty string.
    """
    scope = _TRUST_PREFIX if trust else "evals/agents/<agent>/verdict-*/"
    path = repo / "evals" / "agents" / OWNER_READ_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return f"{path} is missing or not JSON ({exc}); no owner read covers {scope}"
    entry = data.get("trust") if trust and isinstance(data, dict) else data
    recorded = entry.get("hash") if isinstance(entry, dict) else None
    if not isinstance(recorded, str):
        what = "records no `trust` hash" if trust else "records no `hash`"
        return f"a pass needs an owner read of {scope}, and {OWNER_READ_FILE} {what}"
    actual, _ = read_hash(repo, trust=trust)
    if actual != recorded:
        return (
            f"the hash of {scope} at HEAD is {actual}, but {OWNER_READ_FILE} records {recorded}: "
            "the owner has not read this change"
        )
    return ""


def _dirty(repo: Path) -> list[str]:
    """List the uncommitted or untracked paths under the guarded trees, the ledger excepted.

    Returns:
        The paths as `git status --porcelain` prints them.
    """
    out = _git(repo, "status", "--porcelain", "--untracked-files=all", "--", *_GUARDED)
    return [line[3:] for line in out.splitlines() if line[3:] != _LEDGER_PATH]


def _unbound(repo: Path, agent: str) -> list[str]:
    """Tracked files under `evals/agents/<agent>/` that the owner read does not bind.

    `shutil.copytree` in `build_agent_root` copies the whole agent directory into the staged
    root, so a tracked file outside the bound paths reaches the session unread. `split.json` is
    a gate input that the session never uses. This guard reads `git ls-files`, so it sees tracked
    files only; `_ignored` covers the gitignored files of the same directory.

    Returns:
        The repository paths of those files.
    """
    prefix = f"evals/agents/{agent}/"
    tracked = _git(repo, "ls-files", "--", prefix).splitlines()
    return [p for p in tracked if not _BOUND.fullmatch(p) and p != f"{prefix}split.json"]


def _ignored(repo: Path, agent: str) -> list[str]:
    """Gitignored files under `evals/agents/<agent>/`.

    `_dirty` and `_unbound` do not list ignored files, and `shutil.copytree` copies them. The
    scope is the agent directory only: ignored `__pycache__` under `src/claude/` and
    `.claude/skills/` is normal, and the stager leaves it out.

    Returns:
        The repository paths of those files.
    """
    out = _git(
        repo,
        "ls-files",
        "--others",
        "--ignored",
        "--exclude-standard",
        "--",
        f"evals/agents/{agent}/",
    )
    return out.splitlines()


def owner_read_refusal(repo: Path, agent: str | None, *, trust: bool) -> str:
    """The reason to refuse a paid pass, or an empty string.

    A paid pass is any pass that is not a dry run. It needs: no uncommitted or untracked change
    under `evals/agents/`, `src/claude/`, or `.claude/skills/`; the bound-path hash at HEAD equal
    to the one in `owner-read.json`; and, for an agent pass, no tracked file outside the bound
    paths and no gitignored file. A `--trust` pass also needs a matching `trust` hash for
    `evals/agents/_trust/`.

    Args:
        repo: Repository root.
        agent: Agent of an `--agent` pass, else None.
        trust: True for a `--trust` pass.

    Returns:
        The reasons joined by `; `, or an empty string.
    """
    if agent is not None and not _AGENT_NAME.fullmatch(agent):
        return f"bad agent name {agent!r}"
    try:
        reasons = _refusal_reasons(repo, agent, trust=trust)
    except ValueError as exc:
        return str(exc)
    return "; ".join(r for r in reasons if r)


def _refusal_reasons(repo: Path, agent: str | None, *, trust: bool) -> list[str]:
    """Collect each reason of `owner_read_refusal`.

    Returns:
        One entry per check; an empty entry is a check that passed.
    """
    dirty = _dirty(repo)
    reasons = [f"uncommitted or untracked changes: {', '.join(sorted(dirty)[:5])}" if dirty else ""]
    reasons.append(_owner_read_problem(repo, trust=False))
    if trust:
        reasons.append(_owner_read_problem(repo, trust=True))
    stray = _unbound(repo, agent) if agent is not None else []
    if stray:
        reasons.append(
            f"evals/agents/{agent}/ holds tracked files the owner read skips: {stray[:5]}"
        )
    ignored = _ignored(repo, agent) if agent is not None else []
    if ignored:
        reasons.append(
            f"evals/agents/{agent}/ holds gitignored files the stager copies: {ignored[:5]}"
        )
    return reasons


def _abbreviated(rest: list[str]) -> list[str]:
    """Option names in *rest* that are a strict prefix of an option in `_PEEKED`.

    The runner parser accepts a unique prefix of an option name. `main` reads the `_PEEKED`
    options by full name, so a prefix would reach the runner unread. Tokens after `--` go to the
    host, and neither parser reads them as options.

    Returns:
        The prefix names, in argument order.
    """
    before = rest[: rest.index("--")] if "--" in rest else rest
    names = [token.split("=", 1)[0] for token in before if token.startswith("--")]
    return [n for n in names if any(full != n and full.startswith(n) for full in _PEEKED)]


def _refusal(rest: list[str], seen: argparse.Namespace, result: Path | None) -> str:
    """The reason to refuse the runner arguments, or an empty string.

    Args:
        rest: Arguments that go to the runner.
        seen: The `_PEEKED` options that `main` read from *rest*.
        result: Result file that a `--trust` pass reads for its exit code, else None.

    Returns:
        The reason, without the `config error:` prefix.
    """
    short = _abbreviated(rest)
    if short:
        return f"write {' '.join(short)} in full; this wrapper reads {' '.join(_PEEKED)} by name"
    if seen.skill is not None:
        return "this wrapper sets the --skill ledger label; remove it"
    if result is not None and result.exists():
        return f"{result} exists and can be from an earlier pass; pass a new --out"
    return ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--agent", help="agent name under evals/agents/")
    parser.add_argument("--trust", action="store_true", help="run the probe trust cases")
    args, rest = parser.parse_known_args(argv)
    if bool(args.agent) == args.trust:
        print("config error: pass exactly one of --agent NAME or --trust", file=sys.stderr)
        return EXIT_CONFIG
    # The `_PEEKED` options. Flags after `--` go to the host and are not read here.
    peek = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    peek.add_argument("--out", type=Path)
    peek.add_argument("--dry-run", action="store_true")
    peek.add_argument("--skill")
    seen, _ = peek.parse_known_args(rest)
    # A `--trust` pass that is not a dry run has a result file to check. The runner parser exits
    # with code 2 when `--out` is absent, so `trust_exit` is skipped only for an argument error.
    result = None
    if args.trust and not seen.dry_run and seen.out is not None:
        result = seen.out.expanduser().resolve() / "result.json"
    problem = _refusal(rest, seen, result)
    if problem:
        print(f"config error: {problem}", file=sys.stderr)
        return EXIT_CONFIG
    if not seen.dry_run:
        paid = owner_read_refusal(REPO, args.agent, trust=args.trust)
        if paid:
            print(f"config error: a paid pass is refused: {paid}", file=sys.stderr)
            return EXIT_CONFIG
    runner = _skills_run()
    # `run_pass` in the runner passes its module `REPO` to *build*; this line points it at this
    # module's root, which the tests replace.
    runner.REPO = REPO
    label = f"agent:{TRUST_AGENT if args.trust else args.agent}"
    build = build_trust_root if args.trust else partial(build_agent_root, agent=args.agent)
    ledger = REPO / "evals" / "agents" / LEDGER_FILE
    code, timed_out = runner.run_pass(["--skill", label, *rest], build=build, ledger=ledger)
    # A healthy trust pass also returns 3, so only the reason tells a timeout apart.
    if result is None or code == EXIT_CONFIG or timed_out:
        return code
    return trust_exit(result)


if __name__ == "__main__":
    sys.exit(main())
