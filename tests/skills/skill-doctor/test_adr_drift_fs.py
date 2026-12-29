"""adr_drift.py filesystem edges: symlinks, unreadable paths, rejections, atomic output."""

from __future__ import annotations

import errno
import json
import os
import sys
from pathlib import Path
from typing import Any

import adr_corpus
import adr_drift
import pytest
from adr_drift_helpers import (
    ADR_DIR,
    adr_path,
    adr_text,
    commit,
    kinds,
    run_cli,
    scan,
    seeded_repo,
    symlink_or_skip,
)

CANNOT_CHMOD = sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0)
needs_chmod = pytest.mark.skipif(CANNOT_CHMOD, reason="chmod 000 is not enforced here")


def _locate(capsys, repo: Path) -> dict[str, Any]:
    code, out, err = run_cli(capsys, "locate", "--repo", str(repo))
    assert code == 0, err
    result: dict[str, Any] = json.loads(out)
    return result


def test_a_symlinked_adr_file_that_leaves_the_folder_is_rejected_not_read(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    outside = tmp_path / "outside" / "ADR-050-escape.md"
    outside.parent.mkdir()
    outside.write_text(adr_text(50), encoding="utf-8")
    symlink_or_skip(repo / ADR_DIR / "ADR-050-escape.md", outside)

    result = scan(capsys, repo)

    entry = result["locate"]["adr_dirs"][0]
    assert entry["count"] == 1
    rejected = result["locate"]["rejected"]
    assert [r["path"] for r in rejected] == [f"{ADR_DIR}/ADR-050-escape.md"]
    assert "outside the folder" in rejected[0]["reason"]


def test_a_symlinked_adr_file_that_stays_inside_the_folder_is_kept(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    symlink_or_skip(
        repo / ADR_DIR / "ADR-002-alias.md", repo / ADR_DIR / adr_path(1).split("/")[-1]
    )

    result = scan(capsys, repo)

    assert result["locate"]["adr_dirs"][0]["count"] == 2
    assert result["locate"]["rejected"] == []


def test_a_known_folder_name_that_aliases_another_is_read_once_under_its_real_path(
    tmp_path, capsys
):
    """`docs/adr -> decisions`: one folder, one copy of each finding, no false history hit."""
    record = "docs/decisions/ADR-001-x.md"
    repo = seeded_repo(
        tmp_path / "repo", {record: adr_text(1, body="See [gone](ADR-009-missing.md).")}
    )
    symlink_or_skip(repo / "docs/adr", Path("decisions"))
    commit(repo, {record: adr_text(1, body="See [gone](ADR-009-missing.md). Edited.")}, "x")
    commit(repo, {"src/new.py": "x = 1\n"}, "refactor: supersede ADR-001 with a queue")

    result = scan(capsys, repo)

    assert [d["path"] for d in result["locate"]["adr_dirs"]] == ["docs/decisions"]
    assert result["locate"]["primary"] == "docs/decisions"
    broken = [f["evidence"]["path"] for f in result["findings"] if f["kind"] == "adr-broken-link"]
    assert broken == [record]
    assert all("docs/adr/" not in json.dumps(f) for f in result["findings"])


def test_a_clean_repository_has_no_read_errors_and_no_rejections(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")

    result = scan(capsys, repo)

    assert result["read_errors"] == [] and result["locate"]["rejected"] == []


@needs_chmod
def test_an_unreadable_adr_file_is_a_read_error_and_the_scan_continues(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo", {adr_path(1): adr_text(1), adr_path(2): adr_text(2)})
    locked = repo / adr_path(2)
    locked.chmod(0)
    try:
        result = scan(capsys, repo)
    finally:
        locked.chmod(0o644)

    assert [e["path"] for e in result["read_errors"]] == [adr_path(2)]
    assert result["read_errors"][0]["error"]


@needs_chmod
def test_an_unlistable_folder_is_a_read_error_and_not_a_missing_directory(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    folder = repo / ADR_DIR
    folder.chmod(0)
    try:
        result = scan(capsys, repo)
    finally:
        folder.chmod(0o755)

    assert [e["path"] for e in result["read_errors"]] == [ADR_DIR]
    assert not [f for f in result["findings"] if f["kind"] == "no-adr-directory"]


def test_marker_pointing_outside_the_repo_is_rejected_with_a_reason(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    (tmp_path / "elsewhere").mkdir()
    (repo / ".adr-dir").write_text("../elsewhere\n", encoding="utf-8")

    rejected = _locate(capsys, repo)["rejected"]

    assert [r["path"] for r in rejected] == [".adr-dir"]
    assert "outside the repository" in rejected[0]["reason"]


def test_marker_pointing_at_a_missing_folder_is_rejected_and_known_folders_still_count(
    tmp_path, capsys
):
    repo = seeded_repo(tmp_path / "repo")
    (repo / ".adr-dir").write_text("docs/nowhere\n", encoding="utf-8")

    result = _locate(capsys, repo)

    assert "missing" in result["rejected"][0]["reason"]
    assert result["primary"] == ADR_DIR


def test_known_folder_symlinked_outside_or_dangling_is_rejected(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    (repo / "docs").mkdir()
    symlink_or_skip(repo / "docs" / "adr", outside)
    symlink_or_skip(repo / "docs" / "decisions", tmp_path / "gone")

    rejected = {r["path"]: r["reason"] for r in _locate(capsys, repo)["rejected"]}

    assert "outside the repository" in rejected["docs/adr"]
    assert "missing" in rejected["docs/decisions"]


def test_known_folder_with_an_unaddressable_symlink_is_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = seeded_repo(tmp_path / "repo")
    link = repo.resolve() / "adr"
    symlink_or_skip(link, tmp_path / "gone")
    original = Path.resolve

    def resolve(self: Path, *, strict: bool = False) -> Path:
        if self == link and strict:
            raise OSError(errno.ENAMETOOLONG, "File name too long", str(self))
        return original(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", resolve)

    result = _locate(capsys, repo)

    _expect_equal(result["rejected"], [{"path": "adr", "reason": "symlink target is missing"}])
    _expect_equal(result["read_errors"], [])


def test_a_missing_marker_and_missing_known_folders_are_not_rejections(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")

    assert _locate(capsys, repo)["rejected"] == []


def test_the_summary_line_reports_truncation_and_the_read_error_count(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    commit(repo, {"a.txt": "a"}, "feat: add a")
    out = tmp_path / "o.json"

    code, stdout, _ = run_cli(
        capsys, "scan", "--repo", str(repo), "--out", str(out), "--max-commits", "1"
    )

    assert code == 0
    assert "truncated: true" in stdout and "read_errors: 0" in stdout
    assert "1 commit(s) examined" in stdout


def test_a_failed_replace_leaves_no_output_and_no_temp_file(tmp_path, capsys, monkeypatch):
    repo = seeded_repo(tmp_path / "repo")
    out = tmp_path / "out" / "scan.json"

    def refuse(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(adr_drift.os, "replace", refuse)

    code, _, err = run_cli(capsys, "scan", "--repo", str(repo), "--out", str(out))

    assert code == 2 and "cannot write" in err
    assert not out.exists() and list(out.parent.iterdir()) == []


def test_a_successful_scan_replaces_an_existing_file_whole_and_leaves_no_temp(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    out = tmp_path / "out" / "scan.json"
    out.parent.mkdir()
    out.write_text("stale", encoding="utf-8")

    scan(capsys, repo)

    assert json.loads(out.read_text(encoding="utf-8"))["schema_version"] == 1
    assert [p.name for p in out.parent.iterdir()] == ["scan.json"]


@pytest.mark.parametrize("name", ["2024-01-15-use-uv.md", "20200925-use-uv.md"])
def test_date_prefixed_notes_are_not_numbered_and_not_unparseable(tmp_path, capsys, name):
    repo = seeded_repo(tmp_path / "repo")
    commit(repo, {f"{ADR_DIR}/{name}": "# note\n"}, "docs: dated note")

    result = scan(capsys, repo)

    assert result["locate"]["adr_dirs"][0]["count"] == 1
    assert not [
        f
        for f in result["findings"]
        if f["kind"] in {"adr-unparseable-name", "adr-duplicate-number"}
    ]


@pytest.mark.parametrize(
    "name", ["adr-log.md", "ADR-INDEX.md", "README.md", "index.md", "template.md"]
)
def test_index_log_readme_and_template_names_are_not_unparseable(tmp_path, capsys, name):
    repo = seeded_repo(tmp_path / "repo")
    commit(repo, {f"{ADR_DIR}/{name}": "# list\n"}, "docs: index")

    assert not [f for f in scan(capsys, repo)["findings"] if f["kind"] == "adr-unparseable-name"]


def test_a_record_like_name_with_no_number_is_still_unparseable(tmp_path, capsys):
    repo = seeded_repo(tmp_path / "repo")
    commit(repo, {f"{ADR_DIR}/adr-draft-x.md": "# x\n"}, "docs: draft")

    assert [f for f in scan(capsys, repo)["findings"] if f["kind"] == "adr-unparseable-name"]


def test_an_entry_that_cannot_be_statted_is_a_read_error_and_the_scan_continues(
    tmp_path, capsys, monkeypatch
):
    repo = seeded_repo(tmp_path / "repo")
    (repo / ADR_DIR / "ADR-002-locked.md").write_text(adr_text(2), encoding="utf-8")
    # `Path.is_file` reads this error as False on 3.14, so inject it at `stat`.
    _deny_stat(monkeypatch, repo.resolve() / ADR_DIR / "ADR-002-locked.md")

    result = scan(capsys, repo)

    assert result["locate"]["adr_dirs"][0]["count"] == 1
    errors = result["read_errors"]
    assert [e["path"] for e in errors] == [f"{ADR_DIR}/ADR-002-locked.md"]
    assert "Permission denied" in errors[0]["error"]


def test_an_unread_format_entry_that_cannot_be_statted_is_a_read_error(
    tmp_path, capsys, monkeypatch
):
    repo = seeded_repo(tmp_path / "repo")
    (repo / ADR_DIR / "ADR-002-locked.mdx").write_text(adr_text(2), encoding="utf-8")
    _deny_stat(monkeypatch, repo.resolve() / ADR_DIR / "ADR-002-locked.mdx")

    result = scan(capsys, repo)

    assert [e["path"] for e in result["read_errors"]] == [f"{ADR_DIR}/ADR-002-locked.mdx"]
    assert result["locate"]["rejected"] == []


def test_a_marker_that_cannot_be_statted_is_a_read_error_and_known_folders_still_count(
    tmp_path, capsys, monkeypatch
):
    repo = seeded_repo(tmp_path / "repo")
    (repo / ".adr-dir").write_text("docs/adr\n", encoding="utf-8")
    _deny_stat(monkeypatch, repo.resolve() / ".adr-dir")

    located = _locate(capsys, repo)

    assert [e["path"] for e in located["read_errors"]] == [".adr-dir"]
    assert located["rejected"] == []
    assert [d["path"] for d in located["adr_dirs"]] == [ADR_DIR]


def _root_marker_repo(tmp_path: Path) -> Path:
    return seeded_repo(
        tmp_path / "repo", {".adr-dir": ".\n", "ADR-001-x.md": adr_text(1), "notes.txt": "n"}
    )


def test_a_dot_marker_gives_repo_relative_paths_without_a_dot_slash(tmp_path, capsys):
    repo = _root_marker_repo(tmp_path)

    entry = _locate(capsys, repo)["adr_dirs"][0]
    survey = adr_corpus.find_adr_dirs(repo)

    assert [f.rel for f in survey.dirs[0].files] == ["ADR-001-x.md"]
    assert entry["path"] == "." and survey.markers == [".adr-dir"]


def test_a_dot_marker_rejection_has_no_leading_slash(tmp_path):
    repo = seeded_repo(tmp_path / "repo", {".adr-dir": ".\n", "2024-01-02-pick.md": "# Pick\n"})

    survey = adr_corpus.find_adr_dirs(repo)

    assert [r["path"] for r in survey.rejected] == ["2024-01-02-pick.md"]


def test_a_commit_editing_an_adr_in_a_dot_marker_root_is_not_a_candidate(tmp_path, capsys):
    repo = _root_marker_repo(tmp_path)
    edit = {"ADR-001-x.md": adr_text(1, body="edited")}
    commit(repo, edit, "docs: ADR-001 replaced wording")

    result = scan(capsys, repo)

    assert not [f for f in result["findings"] if f["kind"] == "adr-superseded-by-commit"]


def _expect_equal(actual, expected) -> None:
    if actual != expected:
        pytest.fail(f"Expected {expected!r}, got {actual!r}")


def _deny_stat(monkeypatch, path: Path) -> None:
    original = Path.stat

    def stat(self: Path, *, follow_symlinks: bool = True):
        if self == path:
            raise PermissionError(13, "Permission denied", str(self))
        return original(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", stat)


@pytest.mark.parametrize("name", ["ADR-1234567-choice.md", "1234567-choice.md", "ADR001-choice.md"])
def test_adr_discovery_eval_malformed_only_folder_yields_a_naming_finding(tmp_path, capsys, name):
    path = f"docs/adr/{name}"
    repo = seeded_repo(tmp_path / "repo", {path: "# Choice\n"})

    result = scan(capsys, repo)

    _expect_equal([f["evidence"]["path"] for f in kinds(result, "adr-unparseable-name")], [path])
    _expect_equal(kinds(result, "no-adr-directory"), [])


@pytest.mark.parametrize("path", ["docs/adr/notes.md", "docs/architecture/3d-renderer.md"])
def test_adr_discovery_eval_unrelated_markdown_does_not_make_an_adr_folder(tmp_path, capsys, path):
    repo = seeded_repo(tmp_path / "repo", {path: "# Notes\n"})

    result = scan(capsys, repo)

    _expect_equal(result["locate"]["adr_dirs"], [])
    _expect_equal(result["read_errors"], [])
    _expect_equal(kinds(result, "adr-unparseable-name"), [])
    _expect_equal(len(kinds(result, "no-adr-directory")), 1)


def test_adr_discovery_eval_known_folder_stat_failure_is_reported(tmp_path, capsys, monkeypatch):
    folder = "docs/adr"
    repo = seeded_repo(tmp_path / "repo", {f"{folder}/ADR-001-choice.md": adr_text(1)})
    _deny_stat(monkeypatch, repo.resolve() / folder)

    result = scan(capsys, repo)

    _expect_equal([error["path"] for error in result["read_errors"]], [folder])
    message = result["read_errors"][0]["error"]
    if "Permission denied" not in message:
        pytest.fail(f"Expected a permission error, got {message!r}")
    _expect_equal(kinds(result, "no-adr-directory"), [])


@pytest.mark.parametrize("stat_denied", [True, False], ids=["denied", "missing"])
def test_adr_discovery_eval_link_target_stat_failure_is_distinct_from_absence(
    tmp_path, capsys, monkeypatch, stat_denied
):
    target = "ADR-002-choice.md"
    folder = "docs/adr"
    source = adr_text(1, body=f"See [ADR-002]({target}) twice: [ADR-002]({target}).")
    repo = seeded_repo(tmp_path / "repo", {f"{folder}/ADR-001-choice.md": source})
    if stat_denied:
        _deny_stat(monkeypatch, repo.resolve() / folder / target)

    result = scan(capsys, repo)

    broken = kinds(result, "adr-broken-link")
    if stat_denied:
        _expect_equal([error["path"] for error in result["read_errors"]], [f"{folder}/{target}"])
        message = result["read_errors"][0]["error"]
        if "Permission denied" not in message:
            pytest.fail(f"Expected a permission error, got {message!r}")
        _expect_equal(broken, [])
    else:
        _expect_equal(result["read_errors"], [])
        _expect_equal([finding["evidence"]["target"] for finding in broken], [target])


def test_a_cited_path_that_cannot_be_statted_is_a_read_error_not_a_missing_path(
    tmp_path, capsys, monkeypatch
):
    text = adr_text(1, body="See `src/pkg/file.py`.")
    repo = seeded_repo(tmp_path / "repo", {adr_path(1): text, "src/pkg/file.py": "x\n"})
    _deny_stat(monkeypatch, repo.resolve() / "src/pkg/file.py")

    result = scan(capsys, repo)

    _expect_equal(kinds(result, "adr-cited-path-missing"), [])
    _expect_equal([e["path"] for e in result["read_errors"]], ["src/pkg/file.py"])


def test_a_read_error_beside_the_record_names_the_path_that_failed(tmp_path, capsys, monkeypatch):
    text = adr_text(1, body="See `src/gone.py`.")
    repo = seeded_repo(tmp_path / "repo", {adr_path(1): text, "src/keep.py": "x\n"})
    _deny_stat(monkeypatch, repo.resolve() / ADR_DIR / "src/gone.py")

    result = scan(capsys, repo)

    _expect_equal(kinds(result, "adr-cited-path-missing"), [])
    _expect_equal([e["path"] for e in result["read_errors"]], [f"{ADR_DIR}/src/gone.py"])
