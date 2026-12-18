"""check-paths: glob matching, git diffs, the trusted protected list, and the eval-commit rule."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_paths
from scripts.factory.loop_core import (
    DEFAULT_BLUEPRINT,
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    JsonObject,
    LoopError,
    blueprint_repo_path,
)
from tests.factory.factory_helpers import (
    CONFIG,
    check_contains,
    check_equal,
    check_in,
    git,
    printed,
)

if TYPE_CHECKING:
    from pathlib import Path

PATTERNS = [*CONFIG["protected_paths"], "scripts/factory/**", "tests/factory/**", "scripts/ci/**"]
BLUEPRINT_REL = blueprint_repo_path(DEFAULT_BLUEPRINT)
BLUEPRINT_TEXT = (
    "config:\n  protected_paths:\n    - evals/**\n    - scripts/factory/**\n"
    "    - .project-toolkit/factory/**\n"
)
FACTORY_PATTERN = ".project-toolkit/factory/**"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("evals/cases/a.yaml", "evals/**"),
        ("evals/a.yaml", "evals/**"),
        ("./evals/a.yaml", "evals/**"),
        (".claude/settings.json", ".claude/settings.json"),
        (".project-toolkit/factory/improvement-loop/blueprint.yaml", FACTORY_PATTERN),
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


def _init_repo(path: Path, blueprint: str | None = BLUEPRINT_TEXT) -> None:
    git(path, "init", "-q", "-b", "main")
    (path / "keep.txt").write_text("a", encoding="utf-8")
    (path / "evals").mkdir()
    (path / "evals" / "old.yaml").write_text("a", encoding="utf-8")
    if blueprint is not None:
        _write_blueprint(path, blueprint)
    _commit(path, "base")


def _write_blueprint(repo: Path, text: str) -> None:
    target = repo / BLUEPRINT_REL
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def _feature(repo: Path) -> None:
    git(repo, "checkout", "-q", "-b", "feature")


def _write(repo: Path, name: str, text: str = "x") -> None:
    target = repo / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_branch_changes_collects_committed_uncommitted_and_untracked(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    _write(tmp_path, "committed.txt", "b")
    _commit(tmp_path, "work")
    _write(tmp_path, "keep.txt", "changed")
    _write(tmp_path, "untracked file.txt", "c")
    check_equal(
        loop_paths.branch_changes("main", tmp_path),
        ["committed.txt", "keep.txt", "untracked file.txt"],
        "paths",
    )


def test_committed_rename_out_of_a_protected_directory_lists_the_old_path(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    git(tmp_path, "commit", "-q", "-m", "move out of evals")
    paths = loop_paths.branch_changes("main", tmp_path)
    # Without --no-renames git reports only "moved.yaml" and the old path is lost.
    check_equal(paths, ["evals/old.yaml", "moved.yaml"], "paths")
    check_equal(loop_paths.match_protected("evals/old.yaml", PATTERNS), "evals/**", "pattern")


def test_uncommitted_rename_lists_the_old_path(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    check_in("evals/old.yaml", loop_paths.branch_changes("main", tmp_path), "paths")


@pytest.mark.parametrize("base", ["--output=x", "-p", ""])
def test_option_like_or_empty_base_is_rejected(tmp_path: Path, base: str) -> None:
    with pytest.raises(LoopError, match="invalid git ref") as excinfo:
        loop_paths.branch_changes(base, tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_unknown_ref_is_external_error(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    with pytest.raises(LoopError, match="failed") as excinfo:
        loop_paths.branch_changes("nope", tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_eval_commit_changes_lists_the_paths_between_merge_base_and_base(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    merge_base = git(tmp_path, "rev-parse", "HEAD")
    _feature(tmp_path)
    _write(tmp_path, "evals/new.yaml")
    base = _commit(tmp_path, "eval")
    _write(tmp_path, "fix.txt")
    _commit(tmp_path, "fix")
    changed = loop_paths.eval_commit_changes(merge_base, base, tmp_path)
    check_equal(changed, ["evals/new.yaml"], "paths")


def test_resolve_merge_base_returns_the_fork_point(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    fork = git(tmp_path, "rev-parse", "HEAD")
    _feature(tmp_path)
    _write(tmp_path, "a.txt")
    _commit(tmp_path, "work")
    check_equal(loop_paths.resolve_merge_base("main", tmp_path), fork, "merge base")


def test_resolve_merge_base_unknown_ref_is_a_config_error(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    with pytest.raises(LoopError, match="cannot find the merge base") as excinfo:
        loop_paths.resolve_merge_base("nope", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_resolve_merge_base_rejects_an_option_like_ref(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="invalid git ref") as excinfo:
        loop_paths.resolve_merge_base("--all", tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_require_descendant_accepts_a_descendant(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    fork = git(tmp_path, "rev-parse", "HEAD")
    _feature(tmp_path)
    _write(tmp_path, "a.txt")
    child = _commit(tmp_path, "work")
    loop_paths.require_descendant(fork, child, tmp_path)
    loop_paths.require_descendant(fork, fork, tmp_path)
    check_equal(loop_paths.eval_commit_changes(fork, child, tmp_path), ["a.txt"], "range")


def test_require_descendant_refuses_an_ancestor(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    older = git(tmp_path, "rev-parse", "HEAD")
    _write(tmp_path, "a.txt")
    newer = _commit(tmp_path, "second")
    with pytest.raises(LoopError, match="not a descendant") as excinfo:
        loop_paths.require_descendant(newer, older, tmp_path)
    check_equal(excinfo.value.code, EXIT_LOGIC, "code")


def test_require_descendant_unknown_base_is_external(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    head = git(tmp_path, "rev-parse", "HEAD")
    with pytest.raises(LoopError, match="cannot compare") as excinfo:
        loop_paths.require_descendant(head, "nope", tmp_path)
    check_equal(excinfo.value.code, EXIT_EXTERNAL, "code")


def test_find_offenders_names_the_diff_and_honours_the_exemption() -> None:
    paths = ["evals/new.yaml", "scripts/factory/a.py", "docs/a.md"]
    patterns = ["evals/**", "scripts/factory/**"]
    branch = loop_paths.find_offenders(paths, patterns, "branch")
    check_equal(
        branch,
        [
            {"path": "evals/new.yaml", "pattern": "evals/**", "diff": "branch"},
            {"path": "scripts/factory/a.py", "pattern": "scripts/factory/**", "diff": "branch"},
        ],
        "branch offenders",
    )
    evals = loop_paths.find_offenders(paths, patterns, "eval-commits", ["evals/**"])
    check_equal([hit["path"] for hit in evals], ["scripts/factory/a.py"], "eval offenders")


def test_load_protected_paths_reads_the_list_committed_at_the_ref(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    paths = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(paths, ["evals/**", "scripts/factory/**", FACTORY_PATTERN], "paths")


def test_working_tree_edit_that_drops_an_entry_changes_nothing(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    # The fix branch removes the evals entry in the working tree and touches an eval.
    _write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    _write(tmp_path, "evals/old.yaml", "tampered")
    patterns = loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    paths = loop_paths.branch_changes("main", tmp_path)
    offending = [path for path in paths if loop_paths.match_protected(path, patterns)]
    check_equal(patterns, ["evals/**", "scripts/factory/**", FACTORY_PATTERN], "patterns")
    check_in("evals/old.yaml", offending, "offending")


def test_ref_without_a_blueprint_is_a_config_error(tmp_path: Path) -> None:
    _init_repo(tmp_path, blueprint=None)
    with pytest.raises(LoopError, match="has no blueprint") as excinfo:
        loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_unknown_ref_is_a_config_error(tmp_path: Path) -> None:
    _init_repo(tmp_path)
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
    _init_repo(tmp_path, blueprint=text)
    with pytest.raises(LoopError) as excinfo:
        loop_paths.load_protected_paths("main", DEFAULT_BLUEPRINT, tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def test_blueprint_outside_the_repository_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(LoopError, match="outside the repository") as excinfo:
        loop_paths.load_protected_paths("main", tmp_path / "blueprint.yaml", tmp_path)
    check_equal(excinfo.value.code, EXIT_CONFIG, "code")


def _check(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, repo: Path, base: str
) -> tuple[int, JsonObject]:
    monkeypatch.setattr(loop_paths, "REPO_ROOT", repo)
    code = cli.main(["check-paths", "--base", base, "--trusted-ref", "main"])
    return code, printed(capsys)


def _offending(out: JsonObject) -> list[JsonObject]:
    return cast("list[JsonObject]", out["offending"])


def test_fix_diff_touching_a_protected_path_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    _write(tmp_path, "evals/x.yaml")
    _write(tmp_path, "src/ok.py")
    _commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "evals/x.yaml", "pattern": "evals/**", "diff": "branch"}],
        "offending",
    )
    check_equal(out["checked"], {"branch": 2, "eval-commits": 0}, "checked")
    check_equal(out["protected_from"], f"{out['merge_base']}:{BLUEPRINT_REL}", "protected_from")
    check_equal(out["trusted_ref"], "main", "trusted_ref")


def test_clean_fix_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    _write(tmp_path, "src/ok.py")
    _commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")


def test_eval_commit_that_edits_the_blueprint_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    _write_blueprint(tmp_path, BLUEPRINT_TEXT + "    - extra/**\n")
    base = _commit(tmp_path, "eval commit that edits the blueprint")
    _write(tmp_path, "src/ok.py")
    _commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": BLUEPRINT_REL, "pattern": FACTORY_PATTERN, "diff": "eval-commits"}],
        "offending",
    )


def test_eval_commit_that_adds_an_eval_file_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    _write(tmp_path, "evals/new-case.yaml")
    base = _commit(tmp_path, "eval commit")
    _write(tmp_path, "src/ok.py")
    _commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")
    check_equal(out["checked"], {"branch": 1, "eval-commits": 1}, "checked")


def test_eval_commit_cannot_weaken_the_list_for_the_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    _write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    base = _commit(tmp_path, "eval commit drops every protected path")
    _write(tmp_path, "evals/old.yaml", "tampered")
    _commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    found = {(hit["path"], hit["diff"]) for hit in _offending(out)}
    check_equal(found, {(BLUEPRINT_REL, "eval-commits"), ("evals/old.yaml", "branch")}, "offenders")


def test_base_that_is_not_a_descendant_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    older = git(tmp_path, "rev-parse", "HEAD")
    _write(tmp_path, "second.txt")
    _commit(tmp_path, "second")
    _feature(tmp_path)
    code, out = _check(capsys, monkeypatch, tmp_path, older)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(str(out["error"]), "not a descendant")


def test_uncommitted_blueprint_edit_does_not_shrink_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    _write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    _write(tmp_path, "evals/old.yaml", "tampered")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_in("evals/old.yaml", [hit["path"] for hit in _offending(out)], "offending paths")


def test_committed_move_out_of_evals_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    git(tmp_path, "commit", "-q", "-m", "move out of evals")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_in("evals/old.yaml", [hit["path"] for hit in _offending(out)], "offending paths")


def test_untracked_file_in_a_protected_directory_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    _feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    _write(tmp_path, "scripts/factory/new.py")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "scripts/factory/new.py", "pattern": "scripts/factory/**", "diff": "branch"}],
        "offending",
    )


def test_missing_blueprint_at_the_merge_base_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path, blueprint=None)
    base = git(tmp_path, "rev-parse", "HEAD")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(out["error"]), "has no blueprint")


def test_unknown_trusted_ref_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _init_repo(tmp_path)
    monkeypatch.setattr(loop_paths, "REPO_ROOT", tmp_path)
    code = cli.main(["check-paths", "--base", "main", "--trusted-ref", "nope"])
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(printed(capsys)["error"]), "cannot find the merge base")
