#!/usr/bin/env python3
"""Run converted agent cases through `claude plugin eval`, one agent per scratch root.

The host selects the main-thread agent from the plugin root `settings.json` key `agent`, so each
root stages one agent's cases and writes that file. Pass-through to `evals/skills/run.py` `main`
keeps the cost ceiling, `--no-publish`, and the ledger logic in one place.

    python3 evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
        --max-cost-usd 1.00 --judge-model haiku --stage 0 --kind trust --dry-run
    python3 evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 ...

The cost line goes to `evals/skills/ledger.jsonl`, the one ledger for every migration pass
(ADR-057, Amendment 2026-11-28, item 7), labeled `agent:<name>`. Host flags go after `--`.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Callable

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
TRUST_AGENT = "zz-probe"
EXIT_CONFIG = 2


class _SkillsRunner(Protocol):
    """The part of `evals/skills/run.py` this wrapper uses."""

    REPO: Path

    def main(self, argv: list[str] | None = None, *, build: Callable[..., Path]) -> int: ...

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
        ValueError: The agent file or the agent's case directory is missing.
    """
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--agent", help="agent name under evals/agents/")
    parser.add_argument("--trust", action="store_true", help="run the probe trust cases")
    args, rest = parser.parse_known_args(argv)
    if bool(args.agent) == args.trust:
        print("config error: pass exactly one of --agent NAME or --trust", file=sys.stderr)
        return EXIT_CONFIG
    runner = _skills_run()
    runner.REPO = REPO
    label = f"agent:{TRUST_AGENT if args.trust else args.agent}"
    build = (
        (lambda repo, work, only=None: build_trust_root(repo, work, only))
        if args.trust
        else partial(build_agent_root, agent=args.agent)
    )
    return int(runner.main(["--skill", label, *rest], build=build))


if __name__ == "__main__":
    sys.exit(main())
