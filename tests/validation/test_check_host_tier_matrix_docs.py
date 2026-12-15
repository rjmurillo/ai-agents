"""Doc table parsing and cross-doc agreement tests for the host tier matrix gate."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from tests.validation.host_tier_matrix_helpers import (
    EXIT_OK,
    GUIDE,
    README,
    TABLE,
    expect_equal,
    expect_exit,
    expect_in,
    failures,
    gate,
    make_repo,
    write,
)

if TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return make_repo(tmp_path, monkeypatch)


def test_clean_repo_passes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    expect_exit(repo, EXIT_OK)
    expect_in("3 hosts, 2 legs examined", capsys.readouterr().out)


def test_find_violations_returns_counts(repo: Path) -> None:
    expect_equal(gate.find_violations(repo), ([], 3, 2))


def test_rows_in_a_different_order_still_agree(repo: Path) -> None:
    reordered = (
        "| Host | Tier | CI job |\n| --- | --- | --- |\n"
        "| Cursor | experimental | None |\n"
        "| Pi | reduced surface | `smoke-pi` |\n"
        "| Codex | Verified | `smoke-codex` |\n"
    )
    write(repo, GUIDE, reordered)
    expect_exit(repo, EXIT_OK)


def test_extra_columns_are_ignored(repo: Path) -> None:
    wide = (
        "| Host | Tier | CI job | Notes |\n| --- | --- | --- | --- |\n"
        "| Codex | verified | `smoke-codex` | a |\n"
        "| Pi | reduced surface | `smoke-pi` | b |\n"
        "| Cursor | experimental | None | c |\n"
    )
    write(repo, README, wide)
    expect_exit(repo, EXIT_OK)


def test_tier_text_is_case_insensitive(repo: Path) -> None:
    write(
        repo, README, TABLE.replace("Verified", "VERIFIED").replace("experimental", "Experimental")
    )
    expect_exit(repo, EXIT_OK)


def test_a_row_may_name_two_jobs(repo: Path) -> None:
    both = TABLE.replace("`smoke-codex` |", "`smoke-codex`, `smoke-pi` |")
    write(repo, README, both)
    write(repo, GUIDE, both)
    expect_exit(repo, EXIT_OK)


def test_table_inside_a_code_fence_is_ignored(repo: Path) -> None:
    fenced = "```markdown\n" + TABLE + "```\n\n" + TABLE
    write(repo, README, fenced)
    expect_exit(repo, EXIT_OK)


def test_fenced_table_alone_counts_as_no_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(repo, README, "~~~\n" + TABLE + "~~~\n")
    err = failures(repo, capsys)
    expect_in(f"{README}: no tier table", err)


def test_class_1_no_table(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, README, "# Readme\n")
    expect_in(f"{README}: no tier table", failures(repo, capsys))


def test_class_1_two_tables(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, GUIDE, TABLE + "\ntext\n\n" + TABLE)
    expect_in(f"{GUIDE}: 2 tier tables", failures(repo, capsys))


def test_class_2_unknown_tier(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, README, TABLE.replace("Verified", "Supported"))
    write(repo, GUIDE, TABLE.replace("Verified", "Supported"))
    err = failures(repo, capsys)
    expect_in(f"{README}: host 'Codex' has unknown tier 'Supported'", err)


def test_class_3_duplicate_host(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, README, TABLE + "| Pi | reduced surface | `smoke-pi` |\n")
    expect_in(f"{README}: host 'Pi' appears more than once", failures(repo, capsys))


def test_class_4_verified_row_without_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = TABLE.replace("`smoke-codex`", "None")
    write(repo, README, both)
    write(repo, GUIDE, both)
    expect_in("host 'Codex' is verified but names no CI job", failures(repo, capsys))


def test_class_4_reduced_surface_row_without_job(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    both = TABLE.replace("`smoke-pi`", "None")
    write(repo, README, both)
    write(repo, GUIDE, both)
    expect_in("host 'Pi' is reduced surface but names no CI job", failures(repo, capsys))


def test_class_4_experimental_row_with_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = TABLE.replace("| None |", "| `smoke-pi` |")
    write(repo, README, both)
    write(repo, GUIDE, both)
    expect_in("host 'Cursor' is experimental but names CI job(s) smoke-pi", failures(repo, capsys))


def test_class_5_unknown_job(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = TABLE.replace("`smoke-pi`", "`smoke-ghost`")
    write(repo, README, both)
    write(repo, GUIDE, both)
    err = failures(repo, capsys)
    expect_in("host 'Pi' names job 'smoke-ghost', which is not a smoke leg", err)


def test_class_5_result_job_is_not_a_leg(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    both = TABLE.replace("`smoke-pi`", "`smoke-result`")
    write(repo, README, both)
    write(repo, GUIDE, both)
    expect_in("names job 'smoke-result'", failures(repo, capsys))


def test_class_6_leg_named_by_no_row_is_reported_per_doc(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    both = TABLE.replace("| Pi | reduced surface | `smoke-pi` |\n", "")
    write(repo, README, both)
    write(repo, GUIDE, both)
    err = failures(repo, capsys)
    expect_in(f"{README}: smoke leg 'smoke-pi' is named by no row", err)
    expect_in(f"{GUIDE}: smoke leg 'smoke-pi' is named by no row", err)


def test_class_7_host_sets_differ(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, GUIDE, TABLE + "| Zed | experimental | None |\n")
    expect_in(f"host 'Zed' is in {GUIDE} but not in {README}", failures(repo, capsys))


def test_class_7_tier_differs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, GUIDE, TABLE.replace("| Pi | reduced surface", "| Pi | verified"))
    expect_in("docs disagree on host 'Pi': tier 'reduced surface'", failures(repo, capsys))


def test_class_7_job_set_differs(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    write(repo, GUIDE, TABLE.replace("`smoke-pi`", "`smoke-pi`, `smoke-codex`"))
    expect_in("docs disagree on host 'Pi': jobs", failures(repo, capsys))


def test_header_with_more_cells_than_the_delimiter_is_no_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: GitHub renders no table when header and delimiter cell counts differ."""
    ragged = (
        "| Host | Tier | CI job | Notes |\n| --- | --- | --- |\n"
        "| Codex | verified | `smoke-codex` |\n"
        "| Pi | reduced surface | `smoke-pi` |\n"
        "| Cursor | experimental | None |\n"
    )
    write(repo, README, ragged)
    expect_in(f"{README}: no tier table", failures(repo, capsys))


def test_delimiter_with_more_cells_than_the_header_is_no_table(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Negative: the mismatch fails in the other direction too."""
    ragged = TABLE.replace("| --- | --- | --- |", "| --- | --- | --- | --- |", 1)
    write(repo, README, ragged)
    expect_in(f"{README}: no tier table", failures(repo, capsys))
