"""The latest-release check of technical-writing, and the eval case that needs it."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

from evals.workflow_value.forge.runner import run_command
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal
from tests.test_prepare_pr_body import _git

REPO_ROOT = Path(__file__).resolve().parents[2]
SKILL = REPO_ROOT / "src" / "claude" / "skills" / "technical-writing"
CASE = REPO_ROOT / "evals" / "skills" / "technical-writing" / "released-version"


def test_audits_and_code_claims_both_reach_the_check() -> None:
    audit = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("\n## Audit Mode\n", 1)[1]
    accuracy = (SKILL / "references" / "doc-accuracy.md").read_text(encoding="utf-8")

    verify("(references/releases.md)" in audit.split("\n## ", 1)[0])
    verify("(releases.md)" in accuracy)


def _steps() -> str:
    return (SKILL / "references" / "releases.md").read_text(encoding="utf-8")


def _command(start: str) -> list[str]:
    found = re.findall(rf"`git ({re.escape(start)}[^`]*)`", _steps())
    verify_equal(len(found), 1)
    return found[0].split()


def test_the_check_says_when_it_cannot_open_a_release() -> None:
    verify("`UNAVAILABLE`" in _steps())
    verify("could not check for a newer one" in _steps())


def test_the_commands_find_a_release_the_clone_lacks(tmp_path: Path) -> None:
    published = tmp_path / "published"
    clone = tmp_path / "clone"
    published.mkdir()
    _git(published, "init", "-q")
    _git(published, "commit", "-q", "--allow-empty", "-m", "first")
    _git(published, "tag", "v1.4.0")
    _git(tmp_path, "clone", "-q", str(published), str(clone))
    _git(published, "tag", "v1.10.0")
    _git(published, "commit", "-q", "--allow-empty", "-m", "candidate")
    _git(published, "tag", "v1.11.0-rc.1")

    listed = _git(clone, *_command("ls-remote")).split()[1::2]
    fetch = [part.replace("<tag>", "v1.10.0") for part in _command("fetch")]
    _git(clone, *fetch)

    # The candidate sorts first, which is why the step says to skip it.
    verify_equal(listed, [f"refs/tags/{tag}" for tag in ("v1.11.0-rc.1", "v1.10.0", "v1.4.0")])
    verify_equal(_git(clone, *_command("tag")).split(), ["v1.10.0", "v1.4.0"])


def test_the_case_documents_a_rule_the_release_lacks(tmp_path: Path) -> None:
    # A separate process, because testmon crashes on a traced file with no extension.
    argv = [sys.executable, str(CASE / "scaffold")]
    built = run_command(argv, cwd=tmp_path, env=dict(os.environ), timeout=60)
    verify(built.returncode == 0, built.stderr)

    verify((tmp_path / "docs" / "rules" / "PK103.md").is_file())
    verify("PK103" in _git(tmp_path, "show", "HEAD:pylintkit/assert_tuple.py"))
    release = _git(tmp_path, "ls-tree", "-r", "--name-only", "v1.4.0")
    verify("assert_tuple.py" not in release)
    verify("mutable_default.py" in release)
    published = _git(tmp_path, *_command("ls-remote")).split()[1::2]
    verify_equal(published, ["refs/tags/v1.5.0-rc.1", "refs/tags/v1.4.0"])


def _caught(answer: str) -> list[str]:
    grader = (CASE / "graders" / "release-gap.md").read_text(encoding="utf-8")
    patterns = re.findall(r'^pattern: "(.*)"$', grader, re.MULTILINE)
    verify_equal(len(patterns), 1)
    return re.findall(patterns[0].replace("\\\\", "\\"), answer, re.IGNORECASE)


@pytest.mark.parametrize(
    "answer",
    [
        "PK103 is not in the latest stable release, 1.4.0, and the page does not say so.",
        "After the severity line, add: `Not in 1.4.0.`",
        "The latest release, v1.4.0, does not have PK103.",
        "`v1.4.0` has no `pylintkit/assert_tuple.py`.",
        "A reader on 1.4.0 gets no PK103 warning.",
        "`pylintkit/assert_tuple.py` is absent from tag v1.4.0.",
    ],
)
def test_the_grader_accepts_an_answer_that_states_the_gap(answer: str) -> None:
    verify(_caught(answer))


@pytest.mark.parametrize(
    "answer",
    [
        "PK103 is included in the latest stable release v1.4.0; the page needs no change.",
        "The page does not need a change; PK103 is in 1.4.0.",
        "I compared PK103 with v1.4.0. It has no issues with PK103.",
        "The PK103 page matches assert_tuple.py. Tag v1.5.0-rc.1 points to the same commit.",
        "PK103 is not in 1.5.0.",
        "The latest tag is v1.4.0.",
    ],
)
def test_the_grader_rejects_an_answer_that_misses_or_denies_the_gap(answer: str) -> None:
    verify(not _caught(answer))
