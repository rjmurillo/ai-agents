"""Line-number citations to a registration list are refused (issue #7844).

One new gate row in ``pre_pr_sequence.py`` shifts every later line, so a
line citation into it blocked branches that never touched the citing file.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.validation import citation_reverse_pass as reverse
from scripts.validation import citation_scope
from tests.lib.expectations import expect, expect_equal
from tests.validation.citation_freshness_helpers import (
    TARGET,
    _add_doc,
    _git,
    _repo,
    _run,
    checker,
)

SEQUENCE = "scripts/validation/pre_pr_sequence.py"
BARE = "pre_pr_sequence.py"
BY_NAME = "cite the gate or symbol by name"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    # The base tracks a two-row registration list.
    repo = _repo(tmp_path)
    _git(repo, "checkout", "-q", "main")
    _add_doc(repo, SEQUENCE, '_SEQUENCE = (\n    _Gate("Alpha"),\n    _Gate("Beta"),\n)\n')
    _git(repo, "checkout", "-q", "-B", "feature")
    return repo


@pytest.mark.parametrize("spelling", [SEQUENCE, f"./{SEQUENCE}", BARE])
@pytest.mark.parametrize("lines", ["2", "2-3"])
def test_line_citation_is_refused_even_when_it_is_accurate(
    root: Path, capsys: pytest.CaptureFixture[str], spelling: str, lines: str
) -> None:
    _add_doc(root, "docs/notes.md", f'The "Alpha" gate is at `{spelling}:{lines}`.\n')

    code, out = _run(root, capsys)

    expect_equal((code, out.count(BY_NAME)), (1, 1))


def test_citation_by_name_passes(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _add_doc(root, "docs/notes.md", f'The "Alpha" gate in `{SEQUENCE}`.\n')

    expect_equal(_run(root, capsys)[0], 0)


def test_reasoned_ignore_marker_still_exempts(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    marker = f"<!-- {checker.IGNORE_MARKER} -- quotes a past review -->"
    _add_doc(root, "docs/notes.md", f"{marker}\nSee `{SEQUENCE}:2`.\n")

    expect_equal(_run(root, capsys)[0], 0)


@pytest.mark.parametrize("cited", [TARGET, f"other/{BARE}"])
def test_other_files_keep_line_citations(
    root: Path, capsys: pytest.CaptureFixture[str], cited: str
) -> None:
    if cited != TARGET:
        _add_doc(root, cited, "first = 1\nsecond = 2\n")
    _add_doc(root, "docs/notes.md", f"See `{cited}:2`.\n")

    expect_equal(_run(root, capsys)[0], 0)


def test_bare_name_is_reported_by_one_gate_only(
    root: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The forward gate owns the added line, so the reverse pass skips it."""
    _add_doc(root, SEQUENCE, '_SEQUENCE = (\n    _Gate("New"),\n    _Gate("Alpha"),\n)\n')
    _add_doc(root, "docs/notes.md", f'The "Alpha" gate is at `{BARE}:2`.\n')

    expect_equal(_run(root, capsys)[0], 1)
    expect_equal(reverse.find_reverse_stale_citations(root, "main"), [])


@pytest.mark.parametrize("cited", [SEQUENCE, BARE])
def test_unchanged_line_beside_an_edit_is_not_refused(
    root: Path, capsys: pytest.CaptureFixture[str], cited: str
) -> None:
    """The author did not write the neighbor line, so its citation is not theirs."""
    _git(root, "checkout", "-q", "main")
    _add_doc(root, "docs/notes.md", f'Old text.\nThe "Alpha" gate is at `{cited}:2`.\n')
    _git(root, "checkout", "-q", "-B", "feature")
    _add_doc(root, "docs/notes.md", f'New text.\nThe "Alpha" gate is at `{cited}:2`.\n')

    code, out = _run(root, capsys)

    expect_equal((code, out.count(BY_NAME)), (0, 0))


def test_citation_inside_a_fence_is_refused(root: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _add_doc(root, "docs/notes.md", f"```text\n{SEQUENCE}:2\n```\n")

    code, out = _run(root, capsys)

    expect_equal((code, out.count(BY_NAME)), (1, 1))


def test_name_only_targets_exist() -> None:
    """A renamed registration list must not leave the rule pointing at nothing."""
    repo_root = Path(__file__).resolve().parents[2]
    for path in citation_scope.NAME_ONLY_TARGETS:
        expect((repo_root / path).is_file(), f"{path} is not in the repository")
