"""check-paths: glob matching, git diffs, the trusted protected list, and the eval-commit rule."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from scripts.factory import loop_paths, loop_remote
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    LoopError,
)
from tests.factory.factory_helpers import (
    CONFIG,
    check_equal,
    check_in,
    git,
)
from tests.factory.paths_helpers import (
    BLUEPRINT_PATTERNS,
    FACTORY_PATTERN,
    commit,
    feature,
    init_repo,
    write,
    write_blueprint,
)

if TYPE_CHECKING:
    from pathlib import Path

PATTERNS = [*CONFIG["protected_paths"], "scripts/factory/**", "tests/factory/**", "scripts/ci/**"]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("evals/cases/a.yaml", "evals/**"),
        ("evals/a.yaml", "evals/**"),
        ("./evals/a.yaml", "evals/**"),
        (".claude/settings.json", ".claude/settings.json"),
        (".project-toolkit/factory/improvement-loop/blueprint.yaml", FACTORY_PATTERN),
        (".project-toolkit/factory/director.md", None),
        (".project-toolkit/factory/director-extra.md", FACTORY_PATTERN),
        ("scripts/factory/improvement_loop.py", "scripts/factory/**"),
        ("tests/factory/test_queue.py", "tests/factory/**"),
        ("scripts/ci/anti_slop_ts/package.json", "scripts/ci/**"),
        ("secret.txt", "**/secret.txt"),
        ("a/b/secret.txt", "**/secret.txt"),
        ("scripts/other.py", None),
        ("scripts/factoryx/a.py", None),
        ("tests/other/test_a.py", None),
        ("evalsx/a.yaml", None),
        ("docs/evals/a.yaml", None),
        (".claude/settings.json.bak", None),
        (".claude/settings.local.json", None),
        ("mysecret.txt", None),
    ],
)
def test_matching(path: str, expected: str | None) -> None:
    check_equal(loop_paths.match_protected(path, PATTERNS), expected, path)


def test_single_star_does_not_cross_directories() -> None:
    check_equal(loop_paths.match_protected("a/b.txt", ["a/*.txt"]), "a/*.txt", "same level")
    check_equal(loop_paths.match_protected("a/c/b.txt", ["a/*.txt"]), None, "nested")


def test_question_mark_and_special_characters() -> None:
    check_equal(loop_paths.match_protected("a1.py", ["a?.py"]), "a?.py", "one character")
    check_equal(loop_paths.match_protected("a/b.py", ["a?.py"]), None, "slash")
    check_equal(loop_paths.match_protected("x+y.py", ["x+y.py"]), "x+y.py", "plus sign")


def test_branch_changes_collects_committed_uncommitted_and_untracked(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "committed.txt", "b")
    commit(tmp_path, "work")
    write(tmp_path, "keep.txt", "changed")
    write(tmp_path, "untracked file.txt", "c")
    tree = loop_paths.expected_tree("main", "main", tmp_path)
    candidate = loop_paths.expected_tree("HEAD", "main", tmp_path)
    check_equal(
        loop_paths.branch_changes(tree, candidate, tmp_path),
        ["committed.txt", "keep.txt", "untracked file.txt"],
        "paths",
    )


def test_committed_rename_out_of_a_protected_directory_lists_the_old_path(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    git(tmp_path, "commit", "-q", "-m", "move out of evals")
    tree = loop_paths.expected_tree("main", "main", tmp_path)
    candidate = loop_paths.expected_tree("HEAD", "main", tmp_path)
    paths = loop_paths.branch_changes(tree, candidate, tmp_path)
    # Without --no-renames git reports only "moved.yaml" and the old path is lost.
    check_equal(paths, ["evals/old.yaml", "moved.yaml"], "paths")
    check_equal(loop_paths.match_protected("evals/old.yaml", PATTERNS), "evals/**", "pattern")


def test_uncommitted_rename_lists_the_old_path(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    tree = loop_paths.expected_tree("main", "main", tmp_path)
    candidate = loop_paths.expected_tree("HEAD", "main", tmp_path)
    check_in("evals/old.yaml", loop_paths.branch_changes(tree, candidate, tmp_path), "paths")


@pytest.mark.parametrize("ref", ["--output=x", "-p", ""])
def test_option_like_or_empty_refs_are_rejected(tmp_path: Path, ref: str) -> None:
    calls = [
        lambda: loop_paths.branch_changes(ref, "HEAD", tmp_path),
        lambda: loop_paths.branch_changes("HEAD", ref, tmp_path),
        lambda: loop_paths.expected_tree(ref, "main", tmp_path),
        lambda: loop_paths.expected_tree("main", ref, tmp_path),
        lambda: loop_paths.eval_commit_changes(ref, "main", tmp_path),
    ]
    for call in calls:
        with pytest.raises(LoopError, match="invalid git ref") as excinfo:
            call()
        check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_unknown_ref_is_external_error(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="failed") as excinfo:
        loop_paths.branch_changes("nope", "HEAD", tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_expected_tree_of_a_clean_merge_is_the_merged_tree(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "evals/new.yaml")
    base = commit(tmp_path, "eval")
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "main.txt")
    commit(tmp_path, "main moves on")
    git(tmp_path, "checkout", "-q", "feature")
    tree = loop_paths.expected_tree(base, "main", tmp_path)
    listing = git(tmp_path, "ls-tree", "-r", "--name-only", tree)
    check_equal(
        listing.splitlines(),
        sorted(
            [*git(tmp_path, "ls-tree", "-r", "--name-only", "main").splitlines(), "evals/new.yaml"]
        ),
        "tree files",
    )


def test_expected_tree_conflict_is_a_logic_error(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "keep.txt", "feature")
    base = commit(tmp_path, "eval edits keep.txt")
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "keep.txt", "main")
    commit(tmp_path, "main edits keep.txt")
    with pytest.raises(LoopError, match="must be rebuilt") as excinfo:
        loop_paths.expected_tree(base, "main", tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_expected_tree_git_failure_is_external(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="cannot build") as excinfo:
        loop_paths.expected_tree("nope", "main", tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_eval_commit_changes_lists_every_path_between_merge_base_and_base(tmp_path: Path) -> None:
    init_repo(tmp_path)
    merge_base = git(tmp_path, "rev-parse", "HEAD")
    feature(tmp_path)
    write(tmp_path, "evals/new.yaml")
    base = commit(tmp_path, "eval")
    write(tmp_path, "fix.txt")
    commit(tmp_path, "fix")
    changed = loop_paths.eval_commit_changes(merge_base, base, tmp_path)
    check_equal(changed, ["evals/new.yaml"], "paths")


def test_eval_commit_changes_sees_the_content_of_a_merge_commit(tmp_path: Path) -> None:
    init_repo(tmp_path)
    merge_base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "checkout", "-q", "-b", "side")
    write(tmp_path, "evals/side.yaml")
    commit(tmp_path, "side")
    feature(tmp_path)
    write(tmp_path, "evals/own.yaml")
    commit(tmp_path, "own eval")
    git(tmp_path, "merge", "-q", "--no-ff", "--no-commit", "side")
    write(tmp_path, "scripts/ci/y.py")
    base = commit(tmp_path, "merge with extra content")
    changed = loop_paths.eval_commit_changes(merge_base, base, tmp_path)
    check_equal(changed, ["evals/own.yaml", "evals/side.yaml", "scripts/ci/y.py"], "paths")


def test_resolve_merge_base_returns_the_fork_point(tmp_path: Path) -> None:
    init_repo(tmp_path)
    fork = git(tmp_path, "rev-parse", "HEAD")
    feature(tmp_path)
    write(tmp_path, "a.txt")
    commit(tmp_path, "work")
    check_equal(loop_paths.resolve_merge_base("main", "HEAD", tmp_path), fork, "merge base")


def test_resolve_merge_base_unknown_ref_is_a_config_error(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="cannot find the merge base") as excinfo:
        loop_paths.resolve_merge_base("nope", "HEAD", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_resolve_merge_base_rejects_an_option_like_ref(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="invalid git ref") as excinfo:
        loop_paths.resolve_merge_base("--all", "HEAD", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_require_strict_ancestor_accepts_an_earlier_commit(tmp_path: Path) -> None:
    init_repo(tmp_path)
    fork = git(tmp_path, "rev-parse", "HEAD")
    feature(tmp_path)
    write(tmp_path, "a.txt")
    commit(tmp_path, "work")
    check_equal(loop_paths.require_strict_ancestor("main", tmp_path), fork, "commit id")


def test_require_strict_ancestor_refuses_head(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="is HEAD") as excinfo:
        loop_paths.require_strict_ancestor("HEAD", tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_require_strict_ancestor_refuses_a_commit_off_the_branch(tmp_path: Path) -> None:
    init_repo(tmp_path)
    git(tmp_path, "checkout", "-q", "-b", "side")
    write(tmp_path, "side.txt")
    side = commit(tmp_path, "side")
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "main.txt")
    commit(tmp_path, "main work")
    with pytest.raises(LoopError, match="not an ancestor") as excinfo:
        loop_paths.require_strict_ancestor(side, tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_require_strict_ancestor_unknown_base_is_a_usage_error(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="cannot resolve") as excinfo:
        loop_paths.require_strict_ancestor("nope", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_require_strict_ancestor_refuses_an_option_like_base(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="invalid git ref") as excinfo:
        loop_paths.require_strict_ancestor("-x", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_find_offenders_names_the_diff() -> None:
    paths = ["evals/new.yaml", "scripts/factory/a.py", "docs/a.md"]
    patterns = ["evals/**", "scripts/factory/**"]
    check_equal(
        loop_paths.find_offenders(paths, patterns, "branch"),
        [
            {"path": "evals/new.yaml", "pattern": "evals/**", "diff": "branch"},
            {"path": "scripts/factory/a.py", "pattern": "scripts/factory/**", "diff": "branch"},
        ],
        "branch offenders",
    )


def test_eval_range_is_an_allowlist() -> None:
    paths = ["evals/new.yaml", "src/x.md", "docs/a.md"]
    check_equal(
        loop_paths.find_non_eval_paths(paths),
        [
            {"path": "src/x.md", "pattern": "outside evals/**", "diff": "eval-commits"},
            {"path": "docs/a.md", "pattern": "outside evals/**", "diff": "eval-commits"},
        ],
        "non-eval paths",
    )


def test_load_protected_paths_reads_the_list_committed_at_the_ref(tmp_path: Path) -> None:
    init_repo(tmp_path)
    paths = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(paths, BLUEPRINT_PATTERNS, "paths")


def test_working_tree_edit_that_drops_an_entry_changes_nothing(tmp_path: Path) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    # The fix branch removes the evals entry in the working tree and touches an eval.
    write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    write(tmp_path, "evals/old.yaml", "tampered")
    patterns = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    tree = loop_paths.expected_tree("main", "main", tmp_path)
    candidate = loop_paths.expected_tree("HEAD", "main", tmp_path)
    paths = loop_paths.branch_changes(tree, candidate, tmp_path)
    offending = [path for path in paths if loop_paths.match_protected(path, patterns)]
    check_equal(patterns, BLUEPRINT_PATTERNS, "patterns")
    check_in("evals/old.yaml", offending, "offending")


def test_ref_without_a_blueprint_is_a_config_error(tmp_path: Path) -> None:
    init_repo(tmp_path, blueprint=None)
    with pytest.raises(LoopError, match="has no blueprint") as excinfo:
        loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_unknown_ref_is_a_config_error(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="has no blueprint") as excinfo:
        loop_paths.load_protected_paths("nope", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


@pytest.mark.parametrize(
    "text",
    [
        "config: {}\n",
        "config:\n  protected_paths: []\n",
        "config:\n  protected_paths: x\n",
        "- a\n",
        "a: [\n",
    ],
)
def test_unusable_list_is_a_config_error(tmp_path: Path, text: str) -> None:
    init_repo(tmp_path, blueprint=text)
    with pytest.raises(LoopError) as excinfo:
        loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_blueprint_outside_the_repository_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="outside the repository") as excinfo:
        loop_paths.load_protected_paths("main", tmp_path / "blueprint.yaml", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def _with_origin(repo: Path) -> str:
    init_repo(repo)
    git(repo, "update-ref", "refs/remotes/origin/main", "refs/heads/main")
    git(repo, "update-ref", "refs/remotes/origin/feature", "refs/heads/main")
    return git(repo, "rev-parse", "refs/heads/main")


def test_resolve_trusted_ref_accepts_only_origin_main(tmp_path: Path) -> None:
    sha = _with_origin(tmp_path)
    for ref in ("origin/main", "refs/remotes/origin/main"):
        check_equal(loop_paths.resolve_trusted_ref(ref, tmp_path), sha, ref)


@pytest.mark.parametrize(
    "ref",
    ["main", "HEAD", "nope", "refs/heads/main", "origin/feature", "refs/remotes/origin/feature"],
)
def test_resolve_trusted_ref_refuses_anything_else(tmp_path: Path, ref: str) -> None:
    _with_origin(tmp_path)
    with pytest.raises(LoopError, match="does not resolve to") as excinfo:
        loop_paths.resolve_trusted_ref(ref, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def _remote(repo: Path, remote: Path) -> str:
    init_repo(repo)
    git(remote.parent, "init", "-q", "--bare", "-b", "main", remote.name)
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    return git(repo, "rev-parse", "refs/heads/main")


def test_remote_main_sha_reads_the_remote_branch(tmp_path: Path) -> None:
    repo = tmp_path / "work"
    repo.mkdir()
    sha = _remote(repo, tmp_path / "remote.git")
    check_equal(loop_remote.remote_main_sha(repo), sha, "remote sha")


def test_remote_main_sha_fails_without_a_remote(tmp_path: Path) -> None:
    init_repo(tmp_path)
    with pytest.raises(LoopError, match="ls-remote failed") as excinfo:
        loop_remote.remote_main_sha(tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_remote_main_sha_fails_when_the_remote_has_no_main(tmp_path: Path) -> None:
    repo = tmp_path / "work"
    repo.mkdir()
    init_repo(repo)
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", remote.name)
    git(repo, "remote", "add", "origin", str(remote))
    with pytest.raises(LoopError, match="did not report") as excinfo:
        loop_remote.remote_main_sha(repo)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_verified_trusted_sha_returns_the_remote_sha(tmp_path: Path) -> None:
    repo = tmp_path / "work"
    repo.mkdir()
    sha = _remote(repo, tmp_path / "remote.git")
    git(repo, "update-ref", "refs/remotes/origin/main", sha)
    check_equal(loop_paths.verified_trusted_sha("origin/main", repo), sha, "verified sha")


def test_verified_trusted_sha_refuses_a_repointed_local_ref(tmp_path: Path) -> None:
    repo = tmp_path / "work"
    repo.mkdir()
    sha = _remote(repo, tmp_path / "remote.git")
    git(repo, "update-ref", "refs/remotes/origin/main", sha)
    write(repo, "later.txt")
    later = commit(repo, "local only")
    git(repo, "update-ref", "refs/remotes/origin/main", later)
    with pytest.raises(LoopError, match="run git fetch origin") as excinfo:
        loop_paths.verified_trusted_sha("origin/main", repo)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_resolve_trusted_ref_rejects_an_option_like_ref(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="invalid git ref") as excinfo:
        loop_paths.resolve_trusted_ref("--all", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")
