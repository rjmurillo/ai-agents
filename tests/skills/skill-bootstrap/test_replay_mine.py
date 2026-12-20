"""Unit and git-fixture tests for replay_mine: link extraction, blame confirmation, the funnel."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import replay_mine as mine
from replay_helpers import SURFACE, SWALLOW, commit, loader, new_repo, planted_history


def _commit(
    subject: str, body: str = "", pr: int | None = None, sha: str = "f" * 40
) -> dict[str, Any]:
    suffix = mine.SQUASH_SUFFIX.search(subject)
    own = pr if pr is not None else (int(suffix.group(1)) if suffix else None)
    return {
        "sha": sha,
        "parents": ["a" * 40],
        "date": "2026-12-01",
        "subject": subject,
        "body": body,
        "pr": own,
    }


# ---------------------------------------------------------------- link extraction


def test_explicit_phrase_is_tier_one_even_without_a_fix_subject() -> None:
    links = mine.extract_links(_commit("test(x): tighten (#9)", "Regression of #4."), {})
    assert links == [{"ref": "4", "kind": "pr", "tier": 1, "evidence": "Regression of #4"}]


@pytest.mark.parametrize(
    "body",
    ["introduced by #4", "caused in PR #4", "follow-up to #4", "post-merge defects from #4"],
)
def test_every_explicit_phrase_links(body: str) -> None:
    assert [link["ref"] for link in mine.extract_links(_commit("chore: x", body), {})] == ["4"]


def test_fix_subject_cites_any_other_pr_and_sha_as_tier_two() -> None:
    links = mine.extract_links(_commit("fix(x): repair #4 and 1a2b3c4d (#9)"), {})
    assert {(link["ref"], link["tier"]) for link in links} == {("4", 2), ("1a2b3c4d", 2)}


def test_own_pr_number_and_issue_like_words_never_link() -> None:
    assert mine.extract_links(_commit("fix(x): tidy (#9)", "see issue&#4 and #9"), {}) == []


def test_a_non_fix_commit_with_only_a_bare_reference_does_not_link() -> None:
    assert mine.extract_links(_commit("feat(x): add (#9)", "relates to #4"), {}) == []


def test_revert_line_links_the_reverted_commit() -> None:
    links = mine.extract_links(_commit("Revert x", "This reverts commit abcdef1234."), {})
    assert links[0]["kind"] == "sha" and links[0]["tier"] == 1


def test_host_export_introduced_by_and_bug_label() -> None:
    prs = {9: {"number": 9, "introduced_by": [4], "labels": ["Bug"]}}
    links = mine.extract_links(_commit("chore: x (#9)", "also #5", pr=9), prs)
    assert ("4", 1) in {(link["ref"], link["tier"]) for link in links}
    assert ("5", 2) in {(link["ref"], link["tier"]) for link in links}


def test_a_word_made_of_hex_letters_only_is_not_a_sha() -> None:
    assert mine.extract_links(_commit("fix(x): handle deadbeefcafe"), {}) == []


# ---------------------------------------------------------------- inputs


def test_load_prs_accepts_list_and_items_object() -> None:
    assert mine.load_prs(None) == {}
    assert set(mine.load_prs([{"number": 3}])) == {3}
    assert set(mine.load_prs({"items": [{"number": 4}]})) == {4}


@pytest.mark.parametrize(
    "raw", [{"items": "x"}, [{"title": "no number"}], [{"number": 1, "labels": "bug"}]]
)
def test_load_prs_rejects_malformed_exports(raw: object) -> None:
    with pytest.raises(mine.ConfigError):
        mine.load_prs(raw)


def test_reviewable_drops_docs_locks_and_excluded_prefixes() -> None:
    names = ["a.py", "b.md", "c.lock", "gen/d.py", "docs/e.py"]
    assert mine.reviewable(names, False, ("gen/",)) == ["a.py"]
    assert mine.reviewable(names, True, ()) == ["a.py", "b.md", "gen/d.py", "docs/e.py"]


def test_removed_ranges_reads_replaced_and_deleted_lines_only() -> None:
    patch = (
        "--- a/x.py\n+++ b/x.py\n@@ -5,2 +5,2 @@\n-a\n-b\n+c\n+d\n"
        "@@ -9 +9 @@\n-e\n+f\n@@ -12,0 +13,1 @@\n+g\n"
        "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+h\n"
    )
    assert mine.removed_ranges(patch) == {"x.py": [(5, 2), (9, 1)]}


# ---------------------------------------------------------------- git fixture


def test_mine_confirms_planted_pairs_by_blame(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    planted = planted_history(repo, 3)
    result = mine.mine(repo, "HEAD", prs={})
    found = {(c["introducer"], c["fix"]) for c in result["candidates"]}
    assert found == {(p["introducer"], p["fix"]) for p in planted}
    first = result["candidates"][0]
    assert first["blame_lines"] == [{"file": first["files_reviewed"][0], "lines": [5, 6]}]
    assert first["link_tier"] == 1
    assert result["examined"]["candidates_emitted"] == 3
    assert result["truncated"] is False


def test_mine_drops_a_fix_whose_changed_lines_blame_elsewhere(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add (#1)")
    commit(repo, {"a.py": loader("a", SWALLOW) + "X = 1\n"}, "feat(a): constant (#2)")
    commit(
        repo,
        {"a.py": loader("a", SWALLOW) + "X = 2\n"},
        "fix(a): constant value (#3)\n\nFollow-up to #1.",
    )
    result = mine.mine(repo, "HEAD", prs={})
    assert result["candidates"] == []
    assert result["examined"]["no_blame_overlap"] == 1


def test_mine_counts_unresolved_non_ancestor_and_no_shared_file(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\n"}, "feat(a): add (#1)")
    commit(repo, {"b.py": "B = 1\n"}, "fix(b): adjust, follow-up to #1 (#2)")
    commit(repo, {"c.py": "C = 1\n"}, "fix(c): adjust after #99 and #4 (#3)")
    commit(repo, {"d.py": "D = 1\n"}, "feat(d): add (#4)")
    funnel = mine.mine(repo, "HEAD", prs={})["examined"]
    assert funnel["no_shared_reviewable_file"] == 1
    assert funnel["unresolved_links"] == 1
    assert funnel["non_ancestor"] == 1


def test_mine_drops_an_introducer_over_the_size_cap(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    planted_history(repo, 1)
    result = mine.mine(repo, "HEAD", prs={}, max_diff_chars=10)
    assert result["candidates"] == [] and result["examined"]["over_size_cap"] == 1


def test_mine_resolves_a_pr_through_the_host_export_merge_sha(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add without suffix")
    commit(repo, {"a.py": loader("a", SURFACE)}, "fix(a): surface errors from #7 (#8)")
    result = mine.mine(repo, "HEAD", prs={7: {"number": 7, "merge_commit_sha": intro}})
    assert [c["introducer"] for c in result["candidates"]] == [intro]


def test_blame_through_a_merge_counts_commits_it_brought_in(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "-b", "topic"], check=True)
    inner = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add")
    subprocess.run(["git", "-C", str(repo), "checkout", "-q", "main"], check=True)
    subprocess.run(
        ["git", "-C", str(repo), "merge", "-q", "--no-ff", "topic", "-m", "Merge (#5)"], check=True
    )
    merge = mine.git(repo, "rev-parse", "HEAD").strip()
    commit(repo, {"a.py": loader("a", SURFACE)}, "fix(a): surface errors (#6)\n\nIntroduced by #5.")
    assert mine.introducer_commits(repo, merge) == {merge, inner}
    result = mine.mine(repo, "HEAD", prs={})
    assert [c["introducer"] for c in result["candidates"]] == [merge]


def test_git_failures_raise_git_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = new_repo(tmp_path / "repo")
    with pytest.raises(mine.GitError):
        mine.git(repo, "show", "nope-not-a-ref")

    def missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError

    monkeypatch.setattr(subprocess, "run", missing)
    with pytest.raises(mine.GitError, match="not installed"):
        mine.run_git(repo, "status")


def test_git_timeout_raises_git_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired("git", 1)

    monkeypatch.setattr(subprocess, "run", slow)
    with pytest.raises(mine.GitError, match="timed out"):
        mine.run_git(tmp_path, "status")


def test_repo_root_and_resolve_commit_reject_bad_input(tmp_path: Path) -> None:
    with pytest.raises(mine.ConfigError):
        mine.repo_root(tmp_path / "missing")
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(mine.ConfigError):
        mine.repo_root(plain)
    repo = new_repo(tmp_path / "repo")
    assert mine.resolve_commit(repo, "--all") is None
    assert mine.resolve_commit(repo, "") is None
    assert mine.resolve_commit(repo, "HEAD") == mine.git(repo, "rev-parse", "HEAD").strip()


@pytest.mark.parametrize(
    "raw",
    [
        [{"number": True}],
        [{"number": -1}],
        [{"number": 1, "introduced_by": [True]}],
        [{"number": 1}, {"number": 1}],
    ],
)
def test_load_prs_rejects_ambiguous_identifiers(raw: object) -> None:
    with pytest.raises(mine.ConfigError):
        mine.load_prs(raw)


def test_git_uses_target_even_inside_another_repo_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "repo")
    other = new_repo(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert mine.repo_root(repo) == repo


def test_git_treats_changed_files_as_literal_paths(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    sha = commit(repo, {"a[1].py": "intended\n", "a1.py": "unrelated\n"}, "feat: both")
    patch = mine.commit_patch(repo, sha, ["a[1].py"])
    assert "+intended" in patch
    assert "+unrelated" not in patch


def test_git_handles_spaces_and_non_ascii_file_names(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    name = "résumé code.py"
    intro = commit(repo, {name: "A = 1\n"}, "feat: add (#1)")
    fix = commit(repo, {name: "A = 2\n"}, "fix: change (#2)")
    assert mine.changed_files(repo, intro) == [name]
    assert mine.blame_overlap(repo, intro, fix, [name]) == [{"file": name, "lines": [1]}]


def test_rendered_patch_ignores_repo_diff_settings(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\nB = 2\n"}, "feat: add")
    sha = commit(repo, {"a.py": "A = 3\nB = 2\n"}, "fix: change")
    expected = mine.commit_patch(repo, sha, ["a.py"])
    mine.git(repo, "config", "diff.context", "0")
    for key, value in (("diff.noprefix", "true"), ("color.ui", "always"), ("core.abbrev", "20")):
        mine.git(repo, "config", key, value)
    assert mine.commit_patch(repo, sha, ["a.py"]) == expected
