"""The latest-release check of technical-writing, and the eval case that needs it."""

from __future__ import annotations

import re
import runpy
from pathlib import Path

import pytest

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


def test_the_check_reads_the_tag_and_admits_when_it_cannot() -> None:
    steps = (SKILL / "references" / "releases.md").read_text(encoding="utf-8")

    verify("git tag --sort=-v:refname" in steps)
    verify("`UNAVAILABLE`" in steps)


def test_the_case_documents_a_rule_the_release_lacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    runpy.run_path(str(CASE / "scaffold"))

    verify((tmp_path / "docs" / "rules" / "PK103.md").is_file())
    verify("PK103" in _git(tmp_path, "show", "HEAD:pylintkit/assert_tuple.py"))
    release = _git(tmp_path, "ls-tree", "-r", "--name-only", "v1.4.0")
    verify("assert_tuple.py" not in release)
    verify("mutable_default.py" in release)


def _caught(answer: str) -> list[str]:
    grader = (CASE / "graders" / "release-gap.md").read_text(encoding="utf-8")
    patterns = re.findall(r'^pattern: "(.*)"$', grader, re.MULTILINE)
    verify_equal(len(patterns), 1)
    return re.findall(patterns[0].replace("\\\\", "\\"), answer, re.IGNORECASE)


@pytest.mark.parametrize(
    "answer",
    [
        "PK103 is not in 1.4.0, the latest release.",
        "Version 1.4.0 has two rules. The page adds PK103.",
    ],
)
def test_the_grader_accepts_an_answer_that_names_the_gap(answer: str) -> None:
    verify(_caught(answer))


@pytest.mark.parametrize(
    "answer", ["The PK103 page matches assert_tuple.py.", "The latest tag is v1.4.0."]
)
def test_the_grader_needs_both_the_rule_and_the_version(answer: str) -> None:
    verify(not _caught(answer))
