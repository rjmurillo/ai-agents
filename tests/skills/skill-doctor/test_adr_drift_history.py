"""adr_drift.py scan: git-history findings and truncation."""

from __future__ import annotations

from pathlib import Path

import pytest
from adr_drift_helpers import adr_path, adr_text, commit, git, kinds, scan, seeded_repo


def _repo(tmp_path: Path, adrs: dict[str, str] | None = None) -> Path:
    return seeded_repo(tmp_path / "repo", adrs)


@pytest.mark.parametrize(
    "case",
    [
        pytest.param((2, 3, 2, False), id="shallow-under-limit"),
        pytest.param((2, 2, 2, False), id="shallow-at-limit"),
        pytest.param((2, 1, 1, True), id="shallow-over-limit"),
        pytest.param((None, 4, 3, False), id="full-under-limit"),
        pytest.param((None, 3, 3, False), id="full-at-limit"),
        pytest.param((None, 2, 2, True), id="full-over-limit"),
    ],
)
def test_history_truncation(tmp_path, capsys, monkeypatch, case):
    depth, limit, examined, limited = case
    repo = _repo(tmp_path)
    commit(repo, {"a.txt": "1"}, "chore: one")
    commit(repo, {"b.txt": "1"}, "chore: two")
    if depth is not None:
        clone = tmp_path / "shallow"
        git(repo, "clone", f"--depth={depth}", repo.as_uri(), str(clone))
        repo = clone
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")

    result = scan(capsys, repo, "--max-commits", str(limit))

    shallow = depth is not None
    expected = {
        "examined": examined,
        "shallow": shallow,
        "commit_limit_reached": limited,
        "truncated": shallow or limited,
        "head": git(repo, "rev-parse", "HEAD"),
    }
    assert {key: result[key] for key in expected} == expected


def test_since_limits_the_window(tmp_path, capsys):
    repo = _repo(tmp_path)
    commit(repo, {"a.txt": "1"}, "chore: old", date="2020-01-01T00:00:00")
    commit(repo, {"b.txt": "1"}, "chore: new", date="2024-06-01T00:00:00")

    everything = scan(capsys, repo, "--since", "2000-01-01", name="all.json")
    recent = scan(capsys, repo, "--since", "2022-01-01", name="recent.json")

    assert everything["examined"] == 3
    assert recent["examined"] == 1 and recent["truncated"] is False


def test_empty_repository_scans_with_no_head(tmp_path, capsys):
    from adr_drift_helpers import init_repo

    repo = init_repo(tmp_path / "repo")

    result = scan(capsys, repo)

    assert result["head"] is None and result["examined"] == 0


def test_commit_replacing_an_accepted_adr_is_a_candidate(tmp_path, capsys):
    repo = _repo(tmp_path)
    commit(repo, {"a.txt": "1"}, "refactor: replace the approach in ADR-001 with a queue")

    found = kinds(scan(capsys, repo), "adr-superseded-by-commit")

    assert len(found) == 1 and found[0]["confidence"] == "heuristic"
    assert found[0]["evidence"]["number"] == 1 and "Candidate" in found[0]["suggested_fix"]


def test_superseded_adr_or_unrelated_adr_mention_is_not_a_candidate(tmp_path, capsys):
    repo = _repo(tmp_path, {adr_path(1): adr_text(1, status="superseded")})
    commit(repo, {"a.txt": "1"}, "refactor: replace the approach in ADR-001 with a queue")
    commit(repo, {"b.txt": "1"}, "docs: link ADR-001 from the readme")

    assert kinds(scan(capsys, repo), "adr-superseded-by-commit") == []


def test_commit_that_touches_the_adr_itself_is_not_a_candidate(tmp_path, capsys):
    repo = _repo(tmp_path)
    commit(repo, {adr_path(1): adr_text(1, body="edited")}, "docs: ADR-001 replaced wording")

    assert kinds(scan(capsys, repo), "adr-superseded-by-commit") == []


def _cited(tmp_path: Path, date: str = "2025-01-01") -> Path:
    text = adr_text(1, body="Lives in `src/old/module.py`.").replace("2025-01-01", date)
    return _repo(tmp_path, {adr_path(1): text, "src/old/module.py": "x"})


def test_deleting_a_cited_path_after_the_adr_date_is_a_candidate(tmp_path, capsys):
    repo = _cited(tmp_path)
    commit(repo, {"src/old/module.py": None}, "refactor: remove the old module")

    found = kinds(scan(capsys, repo), "adr-contradiction-candidate")

    assert len(found) == 1 and found[0]["evidence"]["cited"] == ["src/old/module.py"]
    assert "Candidate" in found[0]["suggested_fix"]
    assert (found[0]["severity"], found[0]["confidence"]) == ("low", "heuristic")


def test_renaming_a_cited_path_counts_as_removal(tmp_path, capsys):
    repo = _cited(tmp_path)
    git(repo, "mv", "src/old/module.py", "src/old/renamed.py")
    git(repo, "commit", "-q", "-m", "refactor: rename the module")

    assert len(kinds(scan(capsys, repo), "adr-contradiction-candidate")) == 1


def test_unrelated_deletion_or_an_older_commit_is_not_a_candidate(tmp_path, capsys):
    repo = _cited(tmp_path, date="2099-01-01")
    commit(repo, {"src/old/module.py": None}, "refactor: remove the old module")
    other = _cited(tmp_path / "other")
    commit(other, {"src/unrelated.py": "x"}, "feat: add a file")
    commit(other, {"src/unrelated.py": None}, "chore: drop it")

    assert kinds(scan(capsys, repo, name="a.json"), "adr-contradiction-candidate") == []
    assert kinds(scan(capsys, other, name="b.json"), "adr-contradiction-candidate") == []


def test_deleting_a_file_under_a_cited_folder_is_not_a_candidate(tmp_path, capsys):
    text = adr_text(1, body="Modules live in `src/old/`.")
    repo = _repo(tmp_path, {adr_path(1): text, "src/old/module.py": "x", "src/old/keep.py": "x"})
    commit(repo, {"src/old/module.py": None}, "refactor: remove one module")

    assert kinds(scan(capsys, repo), "adr-contradiction-candidate") == []
