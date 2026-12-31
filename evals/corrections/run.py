#!/usr/bin/env python3
"""Run the correction cases through `evals/skills/run.py`.

    python3 evals/corrections/run.py --only CASE --out OUT --max-cost-usd 20 \
        --judge-model claude-sonnet-5-6 --stage 0 --kind baseline --note "why" -- \
        --model claude-sonnet-5-6 --runs 10 --ablation with-without -j 4 --keep-temp

It takes that runner's options and writes to its cost ledger. Only the case tree differs. The
runner copies no `.json` file, so the agent under test cannot read `controls.json`. It stops with
exit 2 before the host starts when a case that it runs has a file, a prompt setting, or a grader
that the gate does not allow. The host gets a copy of the checked cases and nothing else of this tree.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.skills import run as runner
from scripts.validation.check_correction_cases import TREE_FILES, unsafe

CASES = Path(__file__).resolve().parent


def _hold(cases: Path, names: list[str], held: Path) -> list[str]:
    # Copy the cases that run, and return why each unsafe one cannot.
    problems = []
    for name in names:
        if (cases / name).is_symlink():  # A copy of it would be a plain directory.
            problems.append(f"{name}: holds a symlink; commit the files themselves")
        copy = shutil.copytree(cases / name, held / name, symlinks=True, dirs_exist_ok=True)
        problems += [f"{name}: {why}" for why in unsafe(copy)]
    return problems


def main(argv: list[str], cases: Path = CASES) -> int:
    def build(repo: Path, work: Path, only: list[str] | None = None) -> Path:
        # A draft runs before a person reviews it, and the host trusts the whole plugin root.
        found = [p.name for p in sorted(cases.iterdir()) if p.is_dir() and p.name not in TREE_FILES]
        if missing := sorted(set(only or []) - set(found)):
            message = f"--only names no case: {missing}"
            raise ValueError(message)
        with tempfile.TemporaryDirectory() as temp:
            held = Path(temp)
            if problems := _hold(cases, only or found, held):
                raise ValueError("; ".join(problems))
            return runner.build_root(repo, work, cases=held, only=only)

    return runner.run_pass(["--skill", "corrections", *argv], build=build)[0]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
