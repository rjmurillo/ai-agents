#!/usr/bin/env python3
"""Run converted agent cases through `claude plugin eval`, one agent per scratch root.

The host selects the main-thread agent from the plugin root `settings.json` key `agent`, so each
root stages one agent's cases and writes that file. Pass-through to `evals/skills/run.py` `main`
keeps the cost ceiling, `--no-publish`, and the ledger logic in one place.

    python3 evals/agents/run.py --agent qa --out ~/src/scratch/plugin-eval/a1 \
        --max-cost-usd 1.00 --judge-model haiku --stage 0 --kind trust --dry-run
    python3 evals/agents/run.py --trust --out ~/src/scratch/plugin-eval/a2 ...

The ledger is `evals/agents/ledger.jsonl`, labeled `agent:<name>`. Host flags go after `--`.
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
from typing import Any

REPO = Path(__file__).resolve().parents[2]
CASES = Path(__file__).resolve().parent
LEDGER = CASES / "ledger.jsonl"
TRUST_AGENT = "zz-probe"
EXIT_CONFIG = 2


def _skills_run() -> Any:
    spec = importlib.util.spec_from_file_location("skills_run", CASES.parent / "skills" / "run.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _stage_root(repo: Path, work: Path, cases: Path, agent: str, only: list[str] | None) -> Path:
    """Build the scratch root from *cases*, write `settings.json`, prune to `only`."""
    if work.resolve().is_relative_to(repo.resolve()) and ".project-toolkit/scratch" not in str(
        work
    ):
        raise ValueError("--out must be outside the repository (or under .project-toolkit/scratch)")
    runner = _skills_run()
    with tempfile.TemporaryDirectory() as staging:
        staged = Path(staging) / "cases"
        shutil.copytree(cases, staged, ignore=shutil.ignore_patterns("__pycache__"))
        root: Path = runner._skillopt().build_scratch_root(repo / "src" / "claude", staged, work)
    if only:
        keep = {Path(o) for o in only}
        for prompt in sorted((root / "evals").rglob("prompt.md")):
            if prompt.parent.relative_to(root / "evals") not in keep:
                shutil.rmtree(prompt.parent)
        missing = [o for o in only if not (root / "evals" / o / "prompt.md").is_file()]
        if missing:
            raise ValueError(f"--only names no case: {missing}")
    settings = root / "settings.json"
    data = json.loads(settings.read_text(encoding="utf-8")) if settings.is_file() else {}
    data["agent"] = agent
    settings.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")
    return root


def build_agent_root(repo: Path, work: Path, agent: str, only: list[str] | None = None) -> Path:
    """Scratch root with the plugin, only *agent*'s cases, and `agent` set in `settings.json`.

    Cases land at `<root>/evals/<agent>/<case-id>/`; `only` entries use that `<agent>/<case-id>`.
    """
    if not (repo / "src" / "claude" / "agents" / f"{agent}.md").is_file():
        raise ValueError(f"no agent file src/claude/agents/{agent}.md")
    source = repo / "evals" / "agents" / agent
    if not source.is_dir():
        raise ValueError(f"no case directory evals/agents/{agent}")
    with tempfile.TemporaryDirectory() as holder:
        cases = Path(holder) / "cases"
        shutil.copytree(source, cases / agent)
        return _stage_root(repo, work, cases, agent, only)


def build_trust_root(repo: Path, work: Path, only: list[str] | None = None) -> Path:
    """Scratch root with the trust cases and the probe agent selected in `settings.json`."""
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
    return int(runner.main(["--skill", label, *rest], build=build, ledger=LEDGER))


if __name__ == "__main__":
    sys.exit(main())
