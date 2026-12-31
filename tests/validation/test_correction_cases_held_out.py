"""Tests for scripts/validation/correction_cases_held_out.py (issue #8207).

``test_check_correction_cases.py`` checks that the gate runs this rule. These tests need no git.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import yaml

from scripts.validation.correction_cases_held_out import held_out
from tests.ci.publish_wiki_helpers import symlink_or_skip
from tests.lib.expectations import expect, expect_equal
from tests.validation.correction_case_builders import CASE, write

if TYPE_CHECKING:
    from pathlib import Path

TASK = 'First: "do" it.\n\nIt\'s the second line, and it is long enough to fold in two lines.\n'
FOUND = "a correction case belongs in evals/corrections/"


def _prompt(tag: str, task: str = TASK) -> str:
    return f'---\nname: "c"\ntags: ["{tag}"]\n---\n{task}'


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Build a tree with one correction case.

    Returns:
        The root of the tree.
    """
    write(tmp_path, f"{CASE}/prompt.md", _prompt("corpus:correction"))
    return tmp_path


def _problems(repo: Path) -> list[str]:
    return held_out(repo, [repo / CASE])


@pytest.mark.parametrize("where", ["skills/s/c", "skills/s/c/d", "skills/c", "agents/a/cases/c"])
@pytest.mark.parametrize("file", ["prompt.md", "case.yaml"])
@pytest.mark.parametrize(
    "text",
    [
        _prompt("corpus:correction", "Another task."),
        # A copy that lost its corpus tag. The task text still gives it away.
        _prompt("other", TASK.replace("the second", "the\n second")),
    ],
)
def test_a_correction_case_cannot_live_in_a_tuned_tree(
    repo: Path, where: str, file: str, text: str
) -> None:
    write(repo, f"evals/{where}/{file}", text)
    expect_equal(_problems(repo), [f"evals/{where}/{file}: {FOUND}"])


@pytest.mark.parametrize("style", [None, "'", '"', "|", ">"])
def test_a_task_in_any_yaml_style_is_found(repo: Path, style: str | None) -> None:
    text = yaml.safe_dump({"a": [{"prompt": TASK}]}, default_style=style)
    write(repo, "evals/skills/s/c/case.yaml", text)
    expect_equal(_problems(repo), [f"evals/skills/s/c/case.yaml: {FOUND}"])


@pytest.mark.parametrize("name", ["skills/s", "skills/s/c", "agents/a"])
def test_a_split_cannot_list_a_correction_case(repo: Path, name: str) -> None:
    write(repo, f"evals/{name}/split.json", '{"splits": {"train": ["asks-first"], "sel": []}}')
    expect_equal(_problems(repo), [f"evals/{name}/split.json: lists the held-out case asks-first"])


@pytest.mark.parametrize("link", ["skills/s/c", "skills/s", "skills", "agents/a/prompt.md"])
@pytest.mark.parametrize("target", [CASE, "gone"])
def test_a_link_in_a_tuned_tree_is_refused(repo: Path, link: str, target: str) -> None:
    # An optimizer globs through a link, so a linked case would be in its corpus.
    path = repo / "evals" / link
    path.parent.mkdir(parents=True, exist_ok=True)
    symlink_or_skip(path, repo / target)
    problem = f"evals/{link}: a link can lead to a held-out case; commit the files"
    expect(problem in _problems(repo), "the link must be refused")


@pytest.mark.parametrize("text", ["a: [not yaml", "a: 2026-02-30", "a: &a [*a]"])
def test_files_of_other_cases_are_accepted(repo: Path, text: str) -> None:
    write(repo, "evals/skills/s/c/prompt.md", _prompt("other", "Another task."))
    write(repo, "evals/skills/s/split.json", '{"splits": {"train": ["c", "asks-first-v2"]}}')
    write(repo, "evals/skills/s/c/scaffold/split.json", "[1, 2]")
    write(repo, "evals/skills/s/c/scaffold/case.yaml", text)
    (repo / "evals/skills/s/c/scaffold/prompt.md").write_bytes(b"\xff")
    expect_equal(_problems(repo), [])


@pytest.mark.parametrize("prompt", [b"no frontmatter", b"\xff"])
def test_a_case_with_no_readable_task_still_has_its_name_checked(repo: Path, prompt: bytes) -> None:
    (repo / CASE / "prompt.md").write_bytes(prompt)
    write(repo, "evals/skills/s/c/prompt.md", _prompt("other"))
    write(repo, "evals/skills/s/split.json", '["asks-first"]')
    expect_equal(_problems(repo), ["evals/skills/s/split.json: lists the held-out case asks-first"])
