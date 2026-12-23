"""Unit and git-fixture tests for replay_mine: link extraction, blame confirmation, the funnel."""

from __future__ import annotations

from operator import is_
from typing import TYPE_CHECKING
from unittest.mock import Mock

import bootstrap_mine
import pytest
import replay_mine as mine

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

from .replay_helpers import SURFACE, SWALLOW, commit, git, loader, new_repo, planted_history

if TYPE_CHECKING:
    from pathlib import Path

    from bootstrap_mine import Payload


def _commit(subject: str, body: str = "", pr: int | None = None, sha: str = "f" * 40) -> Payload:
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
    verify_equal(links, [{"ref": "4", "kind": "pr", "tier": 1, "evidence": "Regression of #4"}])


@pytest.mark.parametrize(
    "body",
    ["introduced by #4", "caused in PR #4", "follow-up to #4", "post-merge defects from #4"],
)
def test_every_explicit_phrase_links(body: str) -> None:
    verify_equal([link["ref"] for link in mine.extract_links(_commit("chore: x", body), {})], ["4"])


def test_fix_subject_cites_any_other_pr_and_sha_as_tier_two() -> None:
    links = mine.extract_links(_commit("fix(x): repair #4 and 1a2b3c4d (#9)"), {})
    verify_equal({(link["ref"], link["tier"]) for link in links}, {("4", 2), ("1a2b3c4d", 2)})


def test_own_pr_number_and_issue_like_words_never_link() -> None:
    verify_equal(mine.extract_links(_commit("fix(x): tidy (#9)", "see issue&#4 and #9"), {}), [])


def test_a_non_fix_commit_with_only_a_bare_reference_does_not_link() -> None:
    verify_equal(mine.extract_links(_commit("feat(x): add (#9)", "relates to #4"), {}), [])


def test_revert_line_links_the_reverted_commit() -> None:
    links = mine.extract_links(_commit("Revert x", "This reverts commit abcdef1234."), {})
    verify_equal(links[0]["kind"], "sha")
    verify_equal(links[0]["tier"], 1)


def test_host_export_introduced_by_and_bug_label() -> None:
    prs = {9: {"number": 9, "introduced_by": [4], "labels": ["Bug"]}}
    links = mine.extract_links(_commit("chore: x (#9)", "also #5", pr=9), prs)
    verify(("4", 1) in {(link["ref"], link["tier"]) for link in links})
    verify(("5", 2) in {(link["ref"], link["tier"]) for link in links})


def test_a_word_made_of_hex_letters_only_is_not_a_sha() -> None:
    verify_equal(mine.extract_links(_commit("fix(x): handle deadbeefcafe"), {}), [])


# ---------------------------------------------------------------- inputs


def test_load_prs_accepts_list_and_items_object() -> None:
    verify_equal(mine.load_prs(None), {})
    verify_equal(set(mine.load_prs([{"number": 3}])), {3})
    verify_equal(set(mine.load_prs({"items": [{"number": 4}]})), {4})


@pytest.mark.parametrize(
    "raw", [{"items": "x"}, [{"title": "no number"}], [{"number": 1, "labels": "bug"}]]
)
def test_load_prs_rejects_malformed_exports(raw: mine.JsonValue) -> None:
    with pytest.raises(mine.ConfigError):
        mine.load_prs(raw)


def test_reviewable_drops_docs_locks_and_excluded_prefixes() -> None:
    names = ["a.py", "b.md", "c.lock", "gen/d.py", "docs/e.py"]
    verify_equal(mine.reviewable(names, include_docs=False, excludes=("gen/",)), ["a.py"])
    verify_equal(
        mine.reviewable(names, include_docs=True, excludes=()),
        ["a.py", "b.md", "gen/d.py", "docs/e.py"],
    )


def test_removed_ranges_reads_replaced_and_deleted_lines_only() -> None:
    patch = (
        "--- a/x.py\n+++ b/x.py\n@@ -5,2 +5,2 @@\n-a\n-b\n+c\n+d\n"
        "@@ -9 +9 @@\n-e\n+f\n@@ -12,0 +13,1 @@\n+g\n"
        "--- /dev/null\n+++ b/new.py\n@@ -0,0 +1 @@\n+h\n"
    )
    verify_equal(mine.removed_ranges(patch), {"x.py": [(5, 2), (9, 1)]})


# ---------------------------------------------------------------- git fixture


def test_mine_confirms_planted_pairs_by_blame(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    planted = planted_history(repo, 3)
    result = mine.mine(repo, "HEAD", prs={})
    found = {(c["introducer"], c["fix"]) for c in result["candidates"]}
    verify_equal(found, {(p["introducer"], p["fix"]) for p in planted})
    first = result["candidates"][0]
    verify_equal(first["blame_lines"], [{"file": first["files_reviewed"][0], "lines": [5, 6]}])
    verify_equal(first["link_tier"], 1)
    verify_equal(result["examined"]["candidates_emitted"], 3)
    verify(is_(result["truncated"], False))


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
    verify_equal(result["candidates"], [])
    verify_equal(result["examined"]["no_blame_overlap"], 1)


def test_mine_counts_unresolved_non_ancestor_and_no_shared_file(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\n"}, "feat(a): add (#1)")
    commit(repo, {"b.py": "B = 1\n"}, "fix(b): adjust, follow-up to #1 (#2)")
    commit(repo, {"c.py": "C = 1\n"}, "fix(c): adjust after #99 and #4 (#3)")
    commit(repo, {"d.py": "D = 1\n"}, "feat(d): add (#4)")
    funnel = mine.mine(repo, "HEAD", prs={})["examined"]
    verify_equal(funnel["no_shared_reviewable_file"], 1)
    verify_equal(funnel["unresolved_links"], 1)
    verify_equal(funnel["non_ancestor"], 1)


def test_mine_drops_an_introducer_over_the_size_cap(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    planted_history(repo, 1)
    result = mine.mine(repo, "HEAD", prs={}, max_diff_chars=10)
    verify_equal(result["candidates"], [])
    verify_equal(result["examined"]["over_size_cap"], 1)


def test_mine_resolves_a_pr_through_the_host_export_merge_sha(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add without suffix")
    commit(repo, {"a.py": loader("a", SURFACE)}, "fix(a): surface errors from #7 (#8)")
    result = mine.mine(repo, "HEAD", prs={7: {"number": 7, "merge_commit_sha": intro}})
    verify_equal([c["introducer"] for c in result["candidates"]], [intro])


def test_host_export_identifies_a_fix_without_a_squash_suffix(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add")
    fix = commit(repo, {"a.py": loader("a", SURFACE)}, "Merge pull request #8 from develop")
    prs: dict[int, Payload] = {
        7: {"number": 7, "merge_commit_sha": intro},
        8: {"number": 8, "merge_commit_sha": fix, "introduced_by": [7]},
    }
    result = mine.mine(repo, "HEAD", prs=prs)
    verify_equal([(c["introducer_pr"], c["fix_pr"]) for c in result["candidates"]], [(7, 8)])
    prs[9] = {"number": 9, "merge_commit_sha": fix}
    verify_equal(mine.mine(repo, "HEAD", prs=prs)["candidates"], [])


def test_blame_through_a_merge_counts_commits_it_brought_in(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    git(repo, "checkout", "-q", "-b", "topic")
    inner = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add")
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "--no-ff", "topic", "-m", "Merge (#5)")
    merge = mine.git(repo, "rev-parse", "HEAD").strip()
    commit(repo, {"a.py": loader("a", SURFACE)}, "fix(a): surface errors (#6)\n\nIntroduced by #5.")
    verify_equal(mine.introducer_commits(repo, merge), {merge, inner})
    result = mine.mine(repo, "HEAD", prs={})
    verify_equal([c["introducer"] for c in result["candidates"]], [merge])


def test_git_failures_raise_git_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    repo = new_repo(tmp_path / "repo")
    with pytest.raises(mine.GitError):
        mine.git(repo, "show", "nope-not-a-ref")

    monkeypatch.setattr(bootstrap_mine.subprocess, "run", Mock(side_effect=FileNotFoundError))
    with pytest.raises(mine.GitError, match="not installed"):
        mine.run_git(repo, "status")


def test_git_timeout_raises_git_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    timeout = bootstrap_mine.subprocess.TimeoutExpired("git", 1)
    monkeypatch.setattr(bootstrap_mine.subprocess, "run", Mock(side_effect=timeout))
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
    verify(mine.resolve_commit(repo, "--all") is None)
    verify(mine.resolve_commit(repo, "") is None)
    verify_equal(mine.resolve_commit(repo, "HEAD"), mine.git(repo, "rev-parse", "HEAD").strip())


@pytest.mark.parametrize(
    "raw",
    [
        [{"number": True}],
        [{"number": -1}],
        [{"number": 1, "introduced_by": [True]}],
        [{"number": 1, "labels": [{"name": "bug"}]}],
        [{"number": 1}, {"number": 1}],
    ],
)
def test_load_prs_rejects_ambiguous_identifiers(raw: mine.JsonValue) -> None:
    with pytest.raises(mine.ConfigError):
        mine.load_prs(raw)


def test_git_uses_target_even_inside_another_repo_hook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "repo")
    other = new_repo(tmp_path / "other")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    verify_equal(mine.repo_root(repo), repo)


def test_git_treats_changed_files_as_literal_paths(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    sha = commit(repo, {"a[1].py": "intended\n", "a1.py": "unrelated\n"}, "feat: both")
    patch = mine.commit_patch(repo, sha, ["a[1].py"])
    verify("+intended" in patch)
    verify("+unrelated" not in patch)


def test_git_handles_spaces_and_non_ascii_file_names(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    name = "résumé code.py"
    intro = commit(repo, {name: "A = 1\n"}, "feat: add (#1)")
    fix = commit(repo, {name: "A = 2\n"}, "fix: change (#2)")
    verify_equal(mine.changed_files(repo, intro), [name])
    verify_equal(mine.blame_overlap(repo, intro, fix, [name]), [{"file": name, "lines": [1]}])


def test_rendered_patch_ignores_repo_diff_settings(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\nB = 2\n"}, "feat: add")
    sha = commit(repo, {"a.py": "A = 3\nB = 2\n"}, "fix: change")
    expected = mine.commit_patch(repo, sha, ["a.py"])
    mine.git(repo, "config", "diff.context", "0")
    for key, value in (("diff.noprefix", "true"), ("color.ui", "always"), ("core.abbrev", "20")):
        mine.git(repo, "config", key, value)
    verify_equal(mine.commit_patch(repo, sha, ["a.py"]), expected)


def test_rendered_gitlink_patch_ignores_the_submodule_format_setting(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    pinned = commit(repo, {"a.py": "A = 1\n"}, "feat: add")
    mine.git(repo, "update-index", "--add", "--cacheinfo", f"160000,{pinned},vendor")
    mine.git(repo, "commit", "-q", "-m", "chore: pin vendor")
    sha = mine.git(repo, "rev-parse", "HEAD").strip()
    expected = mine.commit_patch(repo, sha, ["vendor"])
    verify(f"+Subproject commit {pinned}" in expected, expected)
    mine.git(repo, "config", "diff.submodule", "log")
    verify_equal(mine.commit_patch(repo, sha, ["vendor"]), expected)


def test_missing_export_commit_does_not_hide_other_candidates(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add (#7)")
    commit(repo, {"a.py": loader("a", SURFACE)}, "fix(a): surface errors from #6 and #7 (#8)")
    result = mine.mine(repo, "HEAD", prs={6: {"number": 6, "merge_commit_sha": "f" * 40}})
    verify_equal(result["examined"]["unresolved_links"], 1)
    verify_equal([c["introducer"] for c in result["candidates"]], [intro])


def test_resolve_commit_reports_git_failure(tmp_path: Path) -> None:
    with pytest.raises(mine.GitError, match="rev-parse"):
        mine.resolve_commit(tmp_path, "f" * 40)


def test_mine_only_marks_truncated_when_an_older_commit_exists(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "old\n"}, "feat: add (#1)")
    commit(repo, {"a.py": "new\n"}, "fix: repair #1 (#2)")
    exact = mine.mine(repo, "HEAD", prs={}, max_commits=3)
    verify(is_(exact["truncated"], False))
    limited = mine.mine(repo, "HEAD", prs={}, max_commits=1)
    verify(is_(limited["truncated"], True))
    verify_equal(limited["examined"]["commits_scanned"], 1)
    verify_equal(limited["examined"]["unresolved_links"], 1)


def test_diff_order_file_cannot_reorder_review_evidence(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    sha = commit(repo, {"a.py": "first\n", "b.py": "second\n"}, "feat: add")
    files = ["a.py", "b.py"]
    expected = mine.commit_patch(repo, sha, files)
    order = tmp_path / "order"
    order.write_text("b.py\n", encoding="utf-8")
    git(repo, "config", "diff.orderFile", str(order))
    verify_equal(mine.changed_files(repo, sha), files)
    verify_equal(mine.commit_patch(repo, sha, files), expected)


def test_inter_hunk_context_cannot_blame_an_unchanged_line(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": "a\nb\nc\n"}, "feat: add")
    fix = commit(repo, {"a.py": "x\nb\ny\n"}, "fix: change")
    git(repo, "config", "diff.interHunkContext", "3")
    hits = mine.blame_overlap(repo, intro, fix, ["a.py"])
    verify_equal(hits, [{"file": "a.py", "lines": [1, 3]}])


def test_blame_ignores_local_revision_exclusions(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\n"}, "feat: add")
    intro = commit(repo, {"a.py": "A = 2\n"}, "feat: double")
    fix = commit(repo, {"a.py": "A = 3\n"}, "fix: change")
    ignored = tmp_path / "ignored"
    ignored.write_text(f"{intro}\n", encoding="utf-8")
    git(repo, "config", "blame.ignoreRevsFile", str(ignored))
    hits = mine.blame_overlap(repo, intro, fix, ["a.py"])
    verify_equal(hits, [{"file": "a.py", "lines": [1]}])


def test_blame_failure_is_not_an_empty_overlap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": "a\n"}, "feat: add")
    fix = commit(repo, {"a.py": "b\n"}, "fix: change")
    monkeypatch.setattr(mine, "removed_ranges", Mock(return_value={"a.py": [(100, 1)]}))
    with pytest.raises(mine.GitError, match="git blame"):
        mine.blame_overlap(repo, intro, fix, ["a.py"])


def test_removed_sql_comments_cannot_replace_the_file_header(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.sql": "-- comment\nSELECT 1;\nSELECT 2;\n"}, "feat: add")
    fix = commit(repo, {"a.sql": "SELECT 1;\nSELECT 3;\n"}, "fix: change")
    hits = mine.blame_overlap(repo, intro, fix, ["a.sql"])
    verify_equal(hits, [{"file": "a.sql", "lines": [1, 3]}])


def test_removed_ranges_decodes_a_quoted_path() -> None:
    patch = '--- "a/résumé \\"file\\".py"\t\n+++ /dev/null\n@@ -1 +0,0 @@\n-old\n'
    verify_equal(mine.removed_ranges(patch), {'résumé "file".py': [(1, 1)]})


def test_mine_reports_a_shallow_clone_as_truncated(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    planted_history(repo, 1)
    clone = tmp_path / "clone"
    git(repo, "clone", "-q", "--depth", "1", repo.as_uri(), str(clone))
    shallow = mine.mine(clone, "HEAD", prs={})
    verify(is_(shallow["shallow"], True))
    verify(is_(shallow["truncated"], True))
    verify(is_(mine.mine(repo, "HEAD", prs={})["shallow"], False))


def test_patch_fingerprint_ignores_blank_context_setting(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "A = 1\n\nB = 1\n"}, "feat: add (#1)")
    sha = commit(repo, {"a.py": "A = 1\n\nB = 2\n"}, "fix: change (#2)")
    before = mine.digest(mine.commit_patch(repo, sha, ["a.py"]))
    git(repo, "config", "diff.suppressBlankEmpty", "true")
    verify_equal(mine.digest(mine.commit_patch(repo, sha, ["a.py"])), before)


def test_patch_fingerprint_ignores_indent_heuristic_setting(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": "a\n    return x\n    return x\n    }\n"}, "feat: add (#1)")
    sha = commit(repo, {"a.py": "a\na\n    return x\n    return x\n    }\n"}, "fix: dup (#2)")
    before = mine.digest(mine.commit_patch(repo, sha, ["a.py"]))
    git(repo, "config", "diff.indentHeuristic", "false")
    verify_equal(mine.digest(mine.commit_patch(repo, sha, ["a.py"])), before)


def test_mine_counts_a_fix_that_renames_the_introduced_file_as_not_shared(tmp_path: Path) -> None:
    # The miner compares new names only. A renaming fix is a counted, visible drop.
    repo = new_repo(tmp_path / "repo")
    commit(repo, {"a.py": loader("a", SWALLOW)}, "feat(a): add (#1)")
    git(repo, "mv", "a.py", "b.py")
    commit(repo, {"b.py": loader("a", SURFACE)}, "fix(a): surface (#2)\n\nFollow-up to #1.")
    result = mine.mine(repo, "HEAD", prs={})
    verify_equal(result["candidates"], [])
    verify_equal(result["examined"]["no_shared_reviewable_file"], 1)


def test_blame_checks_every_removed_range_not_only_the_first_batch(tmp_path: Path) -> None:
    repo = new_repo(tmp_path / "repo")
    spans = mine.MAX_BLAME_RANGES + 50
    base = [f"line {n}\n" for n in range(3 * spans + 3)]
    commit(repo, {"a.py": "".join(base)}, "feat: add")
    late = range(mine.MAX_BLAME_RANGES + 1, spans + 1)
    changed = {3 * k for k in late}
    # Line index 1 is the introducer's too, but the fix leaves it alone.
    edited = [f"new {n}\n" if n in changed | {1} else t for n, t in enumerate(base)]
    intro = commit(repo, {"a.py": "".join(edited)}, "feat: late edits")
    every = {3 * k for k in range(1, spans + 1)}
    fixed = "".join(f"fixed {n}\n" if n in every else t for n, t in enumerate(edited))
    fix = commit(repo, {"a.py": fixed}, "fix: every third line")
    hits = mine.blame_overlap(repo, intro, fix, ["a.py"])
    verify_equal(hits, [{"file": "a.py", "lines": sorted(n + 1 for n in changed)}])


def test_a_forged_hunk_count_is_compared_and_never_expanded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = new_repo(tmp_path / "repo")
    intro = commit(repo, {"a.py": "x\ny\n"}, "feat: add")
    fix = commit(repo, {"a.py": "x\nz\n"}, "fix: second line")
    spans = [(2, 10**15)] * (mine.MAX_BLAME_RANGES + 1)
    monkeypatch.setattr(mine, "removed_ranges", lambda _patch: {"a.py": spans})
    hits = mine.blame_overlap(repo, intro, fix, ["a.py"])
    verify_equal(hits, [{"file": "a.py", "lines": [2]}])
