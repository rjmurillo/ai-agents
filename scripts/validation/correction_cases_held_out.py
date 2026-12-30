"""Rule 4 of ``check_correction_cases.py``: no optimizer reads a correction case (issue #8207)."""

from __future__ import annotations

import contextlib
import importlib
from typing import TYPE_CHECKING, TypeAlias

from scripts.eval.skill_cases import parse_frontmatter

if TYPE_CHECKING:
    from datetime import date
    from pathlib import Path

    YamlValue: TypeAlias = (
        str | int | float | bool | date | list["YamlValue"] | dict[str, "YamlValue"] | None
    )

ROOT = "evals/corrections"
TUNED = ("evals/skills", "evals/agents")
CORPUS_TAG = "corpus:correction"


def _task(prompt: Path) -> str:
    return " ".join(parse_frontmatter(prompt.read_text(encoding="utf-8"), str(prompt))[1].split())


def _strings(value: YamlValue) -> str:
    if isinstance(value, dict):
        value = list(value.values())
    return " ".join(map(_strings, value)) if isinstance(value, list) else str(value)


def _yaml_text(text: str) -> str:
    # evals/corrections/run.py loads this module with a python3 that can lack PyYAML, so the
    # library loads only when a tuned tree has a case.yaml.
    yaml = importlib.import_module("yaml")
    # A date that does not exist is a ValueError. An alias to itself never ends.
    with contextlib.suppress(yaml.YAMLError, ValueError, RecursionError):
        return _strings(yaml.safe_load(text))
    return ""


def _content(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.name.lower() == "case.yaml":  # A quoted value escapes its line ends.
        text += f" {_yaml_text(text)}"
    return " ".join(text.split())


def held_out(repo: Path, cases: list[Path]) -> list[str]:
    """Check rule 4: nothing in the trees that optimizers read uses a correction case.

    Returns:
        The problems found.
    """
    problems = []
    names = {case.name for case in cases}
    tasks = set()
    for case in cases:
        with contextlib.suppress(OSError, ValueError):  # check_case reports it.
            tasks.add(_task(case / "prompt.md"))
    trees = [repo / tree for tree in TUNED]
    for path in (p for tree in trees for p in (tree, *sorted(tree.rglob("*")))):
        name, kind = path.relative_to(repo), path.name.lower()
        if path.is_symlink():  # An optimizer follows a link, and rglob does not.
            problems.append(f"{name}: a link can lead to a held-out case; commit the files")
        elif not path.is_file():
            continue
        # The host runs a case at any depth, from either file.
        elif kind in {"prompt.md", "case.yaml"}:
            text = _content(path)
            if CORPUS_TAG in text or any(task and task in text for task in tasks):
                problems.append(f"{name}: a correction case belongs in {ROOT}/")
        elif kind == "split.json":
            used = [case for case in sorted(names) if f'"{case}"' in _content(path)]
            problems += [f"{name}: lists the held-out case {case}" for case in used]
    return problems
