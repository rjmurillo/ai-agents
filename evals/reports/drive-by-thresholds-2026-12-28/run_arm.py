#!/usr/bin/env python3
"""Run one arm of the drive-by threshold evaluation through `evals/skills/run.py`.

Usage: python3 run_arm.py {new,old,new-loaded,old-loaded} <run.py arguments>

The `new` arm is the plugin of this checkout. The `old` arm replaces the
`avoiding-manufactured-work` folder of the scratch copy with the `SKILL.md` of
the parent of PR #7775. A `-loaded` arm also adds one line to each prompt that
tells the model to load the skill. The checkout itself does not change.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "evals" / "skills"))
import run  # noqa: E402

SKILL = "avoiding-manufactured-work"
OLD_REF = "2b9d84d19^"
LOAD_LINE = f"\nLoad the {SKILL} skill with the Skill tool before you answer.\n"


def build_old(repo: Path, work: Path, *args: object, **kwargs: object) -> Path:
    """Build the scratch root, then swap in the old skill text."""
    root = run.build_root(repo, work, *args, **kwargs)
    folder = root / "skills" / SKILL
    old = subprocess.run(
        ["git", "show", f"{OLD_REF}:src/claude/skills/{SKILL}/SKILL.md"],
        cwd=repo,
        capture_output=True,
        check=True,
    ).stdout
    shutil.rmtree(folder)
    folder.mkdir()
    (folder / "SKILL.md").write_bytes(old)
    return root


def with_load_line(build: Callable[..., Path]) -> Callable[..., Path]:
    """Wrap *build* so each prompt of the scratch root asks for the skill."""

    def wrapped(*args: object, **kwargs: object) -> Path:
        root = build(*args, **kwargs)
        for prompt in (root / "evals").rglob("prompt.md"):
            with prompt.open("a", encoding="utf-8") as handle:
                handle.write(LOAD_LINE)
        return root

    return wrapped


if __name__ == "__main__":
    build = {
        "new": run.build_root,
        "old": build_old,
        "new-loaded": with_load_line(run.build_root),
        "old-loaded": with_load_line(build_old),
    }[sys.argv[1]]
    raise SystemExit(run.main(sys.argv[2:], build=build))
