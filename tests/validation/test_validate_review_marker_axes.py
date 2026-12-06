"""Axis-list validation for the ``/review`` marker (Issue #5113).

A marker's axis list must name only discovered axes, each once. A subset is
allowed because /review selects axes by change risk.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from tests.growth_meter import assert_growth
from tests.step_meter import steps_in
from tests.step_mutants import mutant_of
from tests.validation._review_artifact import commit_message, marker_message

if TYPE_CHECKING:
    from collections.abc import Callable

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "validation" / "validate_review_marker.py"
SELECT_AXES_PATH = REPO_ROOT / ".claude" / "skills" / "review" / "scripts" / "select_axes.py"
REFERENCES = REPO_ROOT / ".claude" / "skills" / "review" / "references"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


vrm = _load("validate_review_marker_axes_under_test", SCRIPT_PATH)
KNOWN = frozenset({"analyst", "qa", "security", "correctness", "taste-lints"})


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return result.stdout.strip()


@pytest.fixture()
def git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "a.txt").write_text("hello\n", encoding="utf-8")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "feat: initial commit")
    return repo


def _marker_commit(repo: Path, *values: str) -> None:
    """Write a marker with one trailer per value; the report backs the last value."""
    tip = _git(repo, "rev-parse", "HEAD")
    message = marker_message(values[-1], tip)
    extra = "".join(f"Reviewed-By: /review@{value} on {tip}\n" for value in values[:-1])
    commit_message(repo, message.replace("Reviewed-By:", extra + "Reviewed-By:", 1))


def test_check_axes_accepts_subset() -> None:
    assert vrm.check_axes(("analyst", "qa"), KNOWN) is None


def test_check_axes_accepts_full_set() -> None:
    assert vrm.check_axes(tuple(sorted(KNOWN)), KNOWN) is None


def test_check_axes_rejects_unknown_name() -> None:
    reason = vrm.check_axes(("analyst", "code-review"), KNOWN)
    assert reason == "unknown axis name(s): code-review"


def test_check_axes_lists_every_unknown_name_sorted() -> None:
    reason = vrm.check_axes(("zeta", "analyst", "alpha"), KNOWN)
    assert reason == "unknown axis name(s): alpha, zeta"


def test_check_axes_rejects_duplicate() -> None:
    reason = vrm.check_axes(("analyst", "analyst", "qa"), KNOWN)
    assert reason == "axis named more than once: analyst"


def test_check_axes_rejects_literal_all() -> None:
    assert vrm.check_axes(("all",), KNOWN) is not None


def test_discover_known_axes_reads_reference_stems(tmp_path: Path) -> None:
    (tmp_path / "alpha.md").write_text("x", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    known = vrm.discover_known_axes(tmp_path)
    assert "alpha" in known
    assert "notes" not in known
    assert set(vrm.LOCAL_AXES) <= known
    assert "correctness" in known


def test_discover_known_axes_covers_the_real_review_skill() -> None:
    known = vrm.discover_known_axes(REFERENCES)
    assert {"analyst", "security", "spec-compliance", "code-quality"} <= known


def test_local_axes_match_select_axes() -> None:
    select_axes = _load("select_axes_under_test_5113", SELECT_AXES_PATH)
    assert vrm.LOCAL_AXES == select_axes.LOCAL_AXES


def test_find_references_dir_is_none_for_canonical_copy() -> None:
    """The canonical copy has no skill sibling; its caller passes --references-dir."""
    assert vrm.find_references_dir() is None


def test_find_references_dir_finds_sibling_of_installed_copy(tmp_path: Path) -> None:
    skill = tmp_path / "skills" / "review"
    (skill / "scripts").mkdir(parents=True)
    (skill / "references").mkdir()
    installed = skill / "scripts" / "validate_review_marker.py"
    installed.write_text(SCRIPT_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    module = _load("installed_copy_under_test_5113", installed)
    assert module.find_references_dir() == (skill / "references").resolve()


def test_default_known_axes_none_for_missing_dir(tmp_path: Path) -> None:
    assert vrm.default_known_axes(tmp_path / "nope") is None


def test_default_known_axes_reads_explicit_dir() -> None:
    assert "analyst" in vrm.default_known_axes(REFERENCES)


def test_validate_ref_rejects_unknown_axis(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,code-review")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert not outcome.ok
    assert outcome.exit_code == 1
    assert "code-review" in outcome.message


def test_validate_ref_rejects_duplicate_axis(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,analyst,qa")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert outcome.exit_code == 1
    assert "more than once" in outcome.message


def test_validate_ref_accepts_subset(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert outcome.ok
    assert outcome.exit_code == 0


def test_validate_ref_accepts_second_trailer_when_first_is_invalid(git_repo: Path) -> None:
    _marker_commit(git_repo, "bogus", "analyst")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert outcome.ok


def test_validate_ref_axes_come_from_references_dir(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,security,correctness")
    assert vrm.validate_ref("HEAD", git_repo, references_dir=REFERENCES).ok


def test_validate_ref_references_dir_rejects_unknown_axis(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,not-an-axis")
    outcome = vrm.validate_ref("HEAD", git_repo, references_dir=REFERENCES)
    assert outcome.exit_code == 1


def test_validate_ref_config_error_without_references_dir(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _marker_commit(git_repo, "analyst")
    monkeypatch.setattr(vrm, "find_references_dir", lambda: None)
    outcome = vrm.validate_ref("HEAD", git_repo)
    assert outcome.exit_code == 2
    assert "references/" in outcome.message


def test_default_known_axes_is_none_for_empty_references_dir(tmp_path: Path) -> None:
    empty = tmp_path / "references"
    empty.mkdir()
    (empty / "notes.txt").write_text("not a prompt\n", encoding="utf-8")
    assert vrm.default_known_axes(empty) is None


def test_validate_ref_config_error_for_empty_references_dir(git_repo: Path, tmp_path: Path) -> None:
    """A forged /review@correctness must not pass when every axis prompt is absent."""
    empty = tmp_path / "references"
    empty.mkdir()
    _marker_commit(git_repo, "correctness")
    outcome = vrm.validate_ref("HEAD", git_repo, references_dir=empty)
    assert outcome.exit_code == 2
    assert "references/" in outcome.message


def test_main_exit_2_for_empty_references_dir(git_repo: Path, tmp_path: Path) -> None:
    empty = tmp_path / "references"
    empty.mkdir()
    _marker_commit(git_repo, "correctness")
    code = vrm.main(["--repo-root", str(git_repo), "--references-dir", str(empty)])
    assert code == 2


def test_validate_ref_stale_marker_wins_over_missing_references(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A marker naming another SHA is exit 1 even with no axis directory."""
    monkeypatch.setattr(vrm, "find_references_dir", lambda: None)
    _git(
        git_repo,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "review: marker",
        "--trailer",
        f"Reviewed-By: /review@analyst on {'b' * 40}",
    )
    outcome = vrm.validate_ref("HEAD", git_repo)
    assert outcome.exit_code == 1
    assert "does not bind" in outcome.message


def test_main_exit_2_for_bad_references_dir(
    git_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _marker_commit(git_repo, "analyst")
    code = vrm.main(["--repo-root", str(git_repo), "--references-dir", str(tmp_path / "missing")])
    assert code == 2


def test_main_passes_with_references_dir(
    git_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    code = vrm.main(["--repo-root", str(git_repo), "--references-dir", str(REFERENCES)])
    assert code == 0
    assert "reviewed:" in capsys.readouterr().out


def test_main_exit_1_for_unknown_axis(git_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _marker_commit(git_repo, "analyst,bogus")
    code = vrm.main(["--repo-root", str(git_repo), "--references-dir", str(REFERENCES)])
    assert code == 1
    assert "bogus" in capsys.readouterr().err


def test_wrong_sha_still_reports_binding_failure(git_repo: Path) -> None:
    _git(
        git_repo,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "review: marker",
        "--trailer",
        f"Reviewed-By: /review@bogus on {'a' * 40}",
    )
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert outcome.exit_code == 1
    assert "does not bind" in outcome.message


# Measured 2026-12-06 on a list of one repeated name: shipped check_axes runs 51 steps at 250,
# 500 and 20,000 names, because Counter counts in C. A rescan of the list for each name ran 2,786
# steps at 250 and 5,536 at 500 (1.99 times) and 0.78 s of CPU at 20,000. The old bound of 1.0 s
# did not fail that rescan. The step bound is stricter than the old one: a pure Python loop over
# the names would also grow with the list, so such a rewrite must move the bound on purpose.
_FORGED_SIZES = (250, 500)
_FORGED_GROWTH = 1.25
_FORGED_REASON = "axis named more than once: analyst"


def _forged_steps(
    check: Callable[[tuple[str, ...], frozenset[str]], str | None], count: int
) -> int:
    axes = ("analyst",) * count
    reasons: list[str | None] = []
    steps = steps_in(lambda: reasons.append(check(axes, KNOWN)), SCRIPT_PATH.parent)
    if reasons != [_FORGED_REASON]:
        pytest.fail(f"the check answered {reasons} on {count} repeated names")
    return steps


def _assert_flat_axis_steps(
    check: Callable[[tuple[str, ...], frozenset[str]], str | None],
) -> None:
    small, large = (_forged_steps(check, count) for count in _FORGED_SIZES)
    assert_growth(small, large, _FORGED_GROWTH, f"steps for {_FORGED_SIZES} repeated names")


def test_check_axes_scales_linearly_on_a_forged_long_list() -> None:
    """The steps for a forged list of repeated names stay flat when the list doubles."""
    _assert_flat_axis_steps(vrm.check_axes)


def test_the_axis_step_bound_fails_when_each_name_is_counted_by_a_rescan() -> None:
    """Negative control: the same check with a per name rescan of the list in place of Counter.

    The mutant gives the same answer as the shipped function, so the check only sees its cost.
    The mutant loops over the names in Python, so its steps grow with the list. A linear rewrite
    that loops in Python would grow the same way and must move the bound on purpose. A rewrite
    that stays inside one C call per distinct name is not seen here.
    """
    rescanning = mutant_of(
        vrm,
        "check_axes",
        "repeated = sorted(axis for axis, count in Counter(axes).items() if count > 1)",
        "repeated = sorted({axis for axis in axes if axes.count(axis) > 1})",
    )

    with pytest.raises(AssertionError, match=r"steps for \(250, 500\) repeated names"):
        _assert_flat_axis_steps(rescanning)


def test_validate_ref_subset_reports_declared_axes_only(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN)
    assert outcome.axes == ("analyst", "correctness")
    assert "taste-lints" not in outcome.message


def test_validate_ref_deep_marker_declares_every_axis(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,qa,security,correctness,taste-lints")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN, required_axes=("taste-lints", "security"))
    assert outcome.ok
    assert outcome.axes == ("analyst", "qa", "security", "correctness", "taste-lints")


def test_validate_ref_missing_required_axis_is_not_verified(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN, required_axes=("taste-lints",))
    assert not outcome.ok
    assert outcome.exit_code == 1
    assert "required axis not declared" in outcome.message
    assert "taste-lints" in outcome.message


def test_validate_ref_required_axis_present_in_subset_passes(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN, required_axes=("correctness",))
    assert outcome.ok


def test_validate_ref_stale_marker_fails_even_when_axis_required(git_repo: Path) -> None:
    _marker_commit(git_repo, "analyst,taste-lints")
    (git_repo / "b.txt").write_text("new code\n", encoding="utf-8")
    _git(git_repo, "add", "b.txt")
    _git(git_repo, "commit", "-q", "-m", "feat: code after review")
    outcome = vrm.validate_ref("HEAD", git_repo, KNOWN, required_axes=("taste-lints",))
    assert not outcome.ok
    assert "required axis" not in outcome.message


def test_main_require_axis_exit_1_when_absent(
    git_repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _marker_commit(git_repo, "analyst,correctness")
    code = vrm.main(
        [
            "--repo-root",
            str(git_repo),
            "--references-dir",
            str(REFERENCES),
            "--require-axis",
            "security",
        ]
    )
    assert code == 1
    assert "required axis not declared" in capsys.readouterr().err
