#!/usr/bin/env python3
"""Run the correction cases through `evals/skills/run.py`.

    python3 evals/corrections/run.py --only CASE --out OUT --max-cost-usd 20 \
        --judge-model claude-sonnet-5-6 --stage 0 --kind baseline --note "why" -- \
        --model claude-sonnet-5-6 --runs 10 --ablation with-without -j 4 --keep-temp

It takes that runner's options and writes to its cost ledger. Only the case tree differs. The
runner copies no `.json` file, so the agent under test cannot read `controls.json`.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

CASES = Path(__file__).resolve().parent


def _runner() -> Any:
    path = CASES.parent / "skills" / "run.py"
    spec = importlib.util.spec_from_file_location("skill_cases_runner", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main(argv: list[str], cases: Path = CASES) -> int:
    runner = _runner()

    def build(repo: Path, work: Path, only: list[str] | None = None) -> Path:
        root: Path = runner.build_root(repo, work, cases=cases, only=only)
        return root

    code: int = runner.run_pass(["--skill", "corrections", *argv], build=build)[0]
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
