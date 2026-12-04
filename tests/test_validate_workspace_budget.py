"""Tests for validate_workspace_budget.py workspace file budget enforcement."""

from __future__ import annotations

from pathlib import Path
from typing import TypeVar

import pytest

from scripts import validate_workspace_budget as budget
from scripts.validate_workspace_budget import (
    FILE_CEILING_BYTES,
    PER_FILE_BUDGET_BYTES,
    TOTAL_BUDGET_BYTES,
    WORKSPACE_FILES,
    BudgetResult,
    FileMetric,
    check_no_tracked_claude_md,
    find_tracked_claude_md,
    main,
    measure_workspace_files,
    validate_budget,
)


class TestConstants:
    def test_total_budget_is_6600(self) -> None:
        assert TOTAL_BUDGET_BYTES == 6600

    def test_per_file_budget_is_3000(self) -> None:
        assert PER_FILE_BUDGET_BYTES == 3000

    def test_workspace_files_includes_expected(self) -> None:
        assert "AGENTS.md" in WORKSPACE_FILES
        assert ".claude/AGENTS.md" in WORKSPACE_FILES


class TestMeasureWorkspaceFiles:
    def test_missing_files_report_zero_bytes(self, tmp_path: Path) -> None:
        metrics = measure_workspace_files(tmp_path)
        for m in metrics:
            assert m.size_bytes == 0
            assert not m.exists

    def test_existing_file_reports_size(self, tmp_path: Path) -> None:
        (tmp_path / "AGENTS.md").write_text("hello", encoding="utf-8")
        metrics = measure_workspace_files(tmp_path, ["AGENTS.md"])
        assert len(metrics) == 1
        assert metrics[0].exists is True
        assert metrics[0].size_bytes == 5

    def test_nested_file_path(self, tmp_path: Path) -> None:
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "AGENTS.md").write_text("x" * 100, encoding="utf-8")
        metrics = measure_workspace_files(tmp_path, [".claude/AGENTS.md"])
        assert metrics[0].exists is True
        assert metrics[0].size_bytes == 100

    def test_custom_file_list(self, tmp_path: Path) -> None:
        (tmp_path / "custom.md").write_text("data", encoding="utf-8")
        metrics = measure_workspace_files(tmp_path, ["custom.md"])
        assert len(metrics) == 1
        assert metrics[0].path == "custom.md"


class TestValidateBudget:
    def test_under_budget_passes(self) -> None:
        metrics = [FileMetric(path="a.md", size_bytes=1000, exists=True)]
        result = validate_budget(metrics)
        assert result.is_valid

    def test_per_file_over_budget_fails(self) -> None:
        metrics = [FileMetric(path="big.md", size_bytes=4000, exists=True)]
        result = validate_budget(metrics, per_file_budget=3000)
        assert not result.is_valid
        assert any("big.md" in e for e in result.errors)

    def test_total_over_budget_fails(self) -> None:
        metrics = [
            FileMetric(path="a.md", size_bytes=2500, exists=True),
            FileMetric(path="b.md", size_bytes=2500, exists=True),
            FileMetric(path="c.md", size_bytes=2500, exists=True),
        ]
        result = validate_budget(metrics, total_budget=6600)
        assert not result.is_valid
        assert any("Total" in e for e in result.errors)

    def test_missing_files_ignored(self) -> None:
        metrics = [FileMetric(path="gone.md", size_bytes=0, exists=False)]
        result = validate_budget(metrics)
        assert result.is_valid

    def test_total_bytes_property(self) -> None:
        metrics = [
            FileMetric(path="a.md", size_bytes=100, exists=True),
            FileMetric(path="b.md", size_bytes=200, exists=True),
        ]
        result = validate_budget(metrics)
        assert result.total_bytes == 300

    def test_exactly_at_budget_passes(self) -> None:
        metrics = [FileMetric(path="a.md", size_bytes=3000, exists=True)]
        result = validate_budget(metrics, total_budget=6600, per_file_budget=3000)
        assert result.is_valid

    def test_one_byte_over_per_file_fails(self) -> None:
        metrics = [FileMetric(path="a.md", size_bytes=3001, exists=True)]
        result = validate_budget(metrics, per_file_budget=3000)
        assert not result.is_valid


class TestMain:
    def test_nonexistent_path_returns_config_error(self) -> None:
        assert main(["--path", "/nonexistent/dir"]) == 2

    def test_under_budget_returns_0(self, tmp_path: Path) -> None:
        (tmp_path / "AGENTS.md").write_text("small", encoding="utf-8")
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "AGENTS.md").write_text("small", encoding="utf-8")
        assert main(["--path", str(tmp_path)]) == 0

    def test_over_budget_returns_1(self, tmp_path: Path) -> None:
        (tmp_path / "AGENTS.md").write_text("x" * 4000, encoding="utf-8")
        assert main(["--path", str(tmp_path)]) == 1

    def test_custom_budgets(self, tmp_path: Path) -> None:
        (tmp_path / "AGENTS.md").write_text("x" * 500, encoding="utf-8")
        assert main(["--path", str(tmp_path), "--per-file-budget", "100"]) == 1
        assert main(["--path", str(tmp_path), "--per-file-budget", "1000"]) == 0

    def test_repo_workspace_files_within_budget(self) -> None:
        """E2E: Verify actual repo workspace files are within budget."""
        repo_root = Path(__file__).resolve().parent.parent
        result = main(["--path", str(repo_root)])
        assert result == 0, (
            "Workspace files exceed budget. Run: python scripts/validate_workspace_budget.py"
        )


class TestCustomCeilingDisplay:
    """Tests for issue #4883: display uses effective ceilings."""

    def test_custom_ceiling_file_above_generic_below_ratchet_passes(self) -> None:
        """A file above PER_FILE_BUDGET_BYTES but below its custom ceiling passes."""
        metrics = [
            FileMetric(path="special.md", size_bytes=4000, exists=True),
        ]
        # Custom ceiling of 5000 > 4000 > generic 3000
        result = validate_budget(metrics, per_file_budget=3000, file_ceilings={"special.md": 5000})
        assert result.is_valid

    def test_custom_ceiling_file_above_ratchet_fails(self) -> None:
        """A file above its custom ceiling fails."""
        metrics = [
            FileMetric(path="special.md", size_bytes=6000, exists=True),
        ]
        result = validate_budget(metrics, per_file_budget=3000, file_ceilings={"special.md": 5000})
        assert not result.is_valid

    def test_custom_ceiling_file_excluded_from_pool_total(self) -> None:
        """Custom-ceiling files do not count toward the shared pool budget."""
        metrics = [
            FileMetric(path="a.md", size_bytes=3000, exists=True),
            FileMetric(path="b.md", size_bytes=3000, exists=True),
            FileMetric(path="custom.md", size_bytes=4000, exists=True),
        ]
        # a + b = 6000 <= 6600 pool; custom excluded from pool
        result = validate_budget(
            metrics,
            total_budget=6600,
            per_file_budget=3000,
            file_ceilings={"custom.md": 5000},
        )
        assert result.is_valid

    def test_pool_exceeds_budget_when_custom_excluded(self) -> None:
        """Pool files alone can exceed budget even when custom file is fine."""
        metrics = [
            FileMetric(path="a.md", size_bytes=3000, exists=True),
            FileMetric(path="b.md", size_bytes=3000, exists=True),
            FileMetric(path="c.md", size_bytes=2000, exists=True),
            FileMetric(path="custom.md", size_bytes=4000, exists=True),
        ]
        # a + b + c = 8000 > 6600; custom excluded
        result = validate_budget(
            metrics,
            total_budget=6600,
            per_file_budget=3000,
            file_ceilings={"custom.md": 5000},
        )
        assert not result.is_valid
        assert any("Total" in e for e in result.errors)


class TestMainDisplayOutput:
    """Tests for issue #4883: main() output matches validation semantics."""

    def test_no_over_with_successful_validation(self, tmp_path: Path, capsys) -> None:
        """AC: cannot produce [OVER] followed by pass unless it names advisory threshold."""
        (tmp_path / "AGENTS.md").write_text("x" * 100, encoding="utf-8")
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "AGENTS.md").write_text("x" * 100, encoding="utf-8")
        (tmp_path / ".github").mkdir()
        (tmp_path / ".github" / "copilot-instructions.md").write_text("x" * 4000, encoding="utf-8")
        rc = main(["--path", str(tmp_path)])
        out = capsys.readouterr().out
        assert rc == 0, out
        assert "[OVER]" not in out
        # The displayed effective ceiling is the contract (PR #5100 review):
        # the custom-ceiling file must show its own limit, and a regression
        # to the generic per-file label must fail here, not pass vacuously.
        copilot_line = next(
            line
            for line in out.splitlines()
            if line.strip().startswith(".github/copilot-instructions.md:")
        )
        custom_ceiling = FILE_CEILING_BYTES[".github/copilot-instructions.md"]
        assert f"(limit {custom_ceiling:,})" in copilot_line
        assert "(limit 3,000)" not in copilot_line

    def test_pool_total_excludes_custom_ceiling_files(self, tmp_path: Path, capsys) -> None:
        """AC: displayed aggregate uses same membership as pass/fail."""
        (tmp_path / "AGENTS.md").write_text("x" * 2000, encoding="utf-8")
        (tmp_path / ".claude").mkdir()
        (tmp_path / ".claude" / "AGENTS.md").write_text("x" * 2100, encoding="utf-8")
        (tmp_path / ".github").mkdir()
        (tmp_path / ".github" / "copilot-instructions.md").write_text("x" * 5000, encoding="utf-8")
        rc = main(["--path", str(tmp_path)])
        out = capsys.readouterr().out
        assert rc == 0
        # Pool total should be 2000+2100 = 4100, not include the 5000
        assert "Pool total: 4,100 / 6,600 bytes" in out


REPO_ROOT = Path(__file__).resolve().parents[1]
_T = TypeVar("_T")


def _expect(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _expect_in(needle: str, haystack: str) -> None:
    if needle not in haystack:
        pytest.fail(f"expected {needle!r} in {haystack!r}")


def _track(monkeypatch: pytest.MonkeyPatch, tracked: frozenset[str] | None) -> None:
    monkeypatch.setattr(budget, "tracked_paths", lambda _root: tracked)


def test_agents_md_only_tree_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _track(monkeypatch, frozenset({"AGENTS.md", ".claude/AGENTS.md"}))
    _expect(find_tracked_claude_md(tmp_path), [])


def test_root_claude_md_fails_with_the_reason(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    _track(monkeypatch, frozenset({"AGENTS.md", "CLAUDE.md"}))
    _expect(main(["--path", str(tmp_path)]), 1)
    out = capsys.readouterr().out
    _expect_in("CLAUDE.md: git tracks a file named CLAUDE.md", out)
    _expect_in("skip every AGENTS.md", out)


def test_claude_local_md_fails_with_its_own_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "AGENTS.md").write_text("x", encoding="utf-8")
    _track(monkeypatch, frozenset({"AGENTS.md", "CLAUDE.local.md"}))
    _expect(main(["--path", str(tmp_path)]), 1)
    _expect_in("CLAUDE.local.md: git tracks a file named CLAUDE.local.md", capsys.readouterr().out)


def test_nested_and_dot_claude_claude_md_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _track(monkeypatch, frozenset({"AGENTS.md", "deep/er/CLAUDE.md", ".claude/CLAUDE.md"}))
    _expect(find_tracked_claude_md(tmp_path), [".claude/CLAUDE.md", "deep/er/CLAUDE.md"])


def test_similar_names_are_not_matched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    names = {"AGENTS.md", "docs/CLAUDE.md.bak", "docs/MYCLAUDE.md", "CLAUDE.local.md.bak"}
    _track(monkeypatch, frozenset(names))
    _expect(find_tracked_claude_md(tmp_path), [])


def test_unanswered_git_fails_open_with_a_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _track(monkeypatch, None)
    result = BudgetResult()
    check_no_tracked_claude_md(tmp_path, result)
    _expect(result.errors, [])
    _expect(
        result.warnings, ["CLAUDE.md guard skipped: git did not list tracked files for this path"]
    )


def test_non_git_tree_is_unanswered(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_text("not tracked anywhere", encoding="utf-8")
    _expect(find_tracked_claude_md(tmp_path), None)


def test_this_checkout_tracks_no_claude_md() -> None:
    _expect(find_tracked_claude_md(REPO_ROOT), [])
