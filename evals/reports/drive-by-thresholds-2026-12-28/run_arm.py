#!/usr/bin/env python3
"""Run one arm of the drive-by threshold evaluation through `evals/skills/run.py`.

Usage: python3 run_arm.py {new,old,new-loaded,old-loaded} <run.py arguments>

Name each case with `--only`, or the run stops before it spends money. The loaded
runs used `--only avoiding-manufactured-work/D3 --only avoiding-manufactured-work/D4`,
then the same with D1 and D8.

The `new` arm is the plugin of this checkout. The `old` arm replaces the
`avoiding-manufactured-work` folder of the scratch copy with the `SKILL.md` that
`OLD_SKILL_FILE` names. For issue #7824 that file is the parent of PR #7775:

    git show 2b9d84d19^:src/claude/skills/avoiding-manufactured-work/SKILL.md > old.md

A `-loaded` arm also adds one line to each prompt that tells the model to load
the skill. The checkout itself does not change.
"""

from __future__ import annotations

import importlib
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "evals" / "skills"))
run = importlib.import_module("run")

SKILL = "avoiding-manufactured-work"
LOAD_LINE = f"\nLoad the {SKILL} skill with the Skill tool before you answer.\n"


# Build the scratch root, then swap in the old skill text and the prompt line the arm asks for.
def build_arm(repo: Path, work: Path, only: list[str] | None = None) -> Path:
    if not only or any(not case.startswith(f"{SKILL}/") for case in only):
        sys.exit(f"name each case: --only {SKILL}/<id>")
    root: Path = run.build_root(repo, work, only=only)
    if ARM.startswith("old"):
        old = Path(os.environ["OLD_SKILL_FILE"]).read_bytes()
        folder = root / "skills" / SKILL
        shutil.rmtree(folder)
        folder.mkdir()
        (folder / "SKILL.md").write_bytes(old)
    if ARM.endswith("-loaded"):
        for prompt in (root / "evals").rglob("prompt.md"):
            with prompt.open("a", encoding="utf-8") as handle:
                handle.write(LOAD_LINE)
    return root


if __name__ == "__main__":
    ARM = sys.argv[1]
    if ARM not in {"new", "old", "new-loaded", "old-loaded"}:
        sys.exit(f"unknown arm: {ARM}")
    if ARM.startswith("old") and "OLD_SKILL_FILE" not in os.environ:
        sys.exit("set OLD_SKILL_FILE to the old SKILL.md")
    raise SystemExit(run.main(sys.argv[2:], build=build_arm))
