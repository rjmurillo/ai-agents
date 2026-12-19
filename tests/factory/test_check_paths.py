"""check-paths end to end: strict base, the eval allowlist, the trusted list, and merges."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

import pytest

from scripts.factory import improvement_loop as cli
from scripts.factory import loop_paths
from scripts.factory.loop_core import (
    EXIT_CONFIG,
    EXIT_EXTERNAL,
    EXIT_LOGIC,
    EXIT_OK,
    JsonObject,
    LoopError,
)
from tests.factory.factory_helpers import check_contains, check_equal, check_in, git, printed
from tests.factory.paths_helpers import (
    BLUEPRINT_REL,
    BLUEPRINT_TEXT,
    FACTORY_PATTERN,
    commit,
    feature,
    init_repo,
    write,
    write_blueprint,
)

if TYPE_CHECKING:
    from pathlib import Path

TRUSTED = "origin/main"
OUTSIDE = "outside evals/**"
WORKFLOW = ".github/workflows/x.yml"
WORKFLOW_PATTERN = ".github/workflows/**"


def _check(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch, repo: Path, base: str
) -> tuple[int, JsonObject]:
    return _check_ref(capsys, monkeypatch, repo, base, TRUSTED)


def _stub_remote(monkeypatch: pytest.MonkeyPatch, repo: Path, reported: str | None = None) -> None:
    """Make ``ls-remote`` report ``reported``, or the local main when none is given."""
    sha = reported or git(repo, "rev-parse", "refs/heads/main")
    monkeypatch.setattr(loop_paths, "remote_main_sha", lambda _cwd: sha)


def _run_check(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    repo: Path,
    base: str,
    trusted_ref: str,
) -> tuple[int, JsonObject]:
    git(repo, "update-ref", f"refs/remotes/{TRUSTED}", "refs/heads/main")
    monkeypatch.setattr(loop_paths, "REPO_ROOT", repo)
    code = cli.main(["check-paths", "--base", base, "--trusted-ref", trusted_ref])
    return code, printed(capsys)


def _check_ref(
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    repo: Path,
    base: str,
    trusted_ref: str,
) -> tuple[int, JsonObject]:
    _stub_remote(monkeypatch, repo)
    return _run_check(capsys, monkeypatch, repo, base, trusted_ref)


def _offending(out: JsonObject) -> list[JsonObject]:
    return cast("list[JsonObject]", out["offending"])


def _found(out: JsonObject) -> set[tuple[str, str]]:
    return {(str(hit["path"]), str(hit["diff"])) for hit in _offending(out)}


def _paths(out: JsonObject) -> list[str]:
    return [str(hit["path"]) for hit in _offending(out)]


def test_fix_diff_touching_a_protected_path_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    write(tmp_path, "evals/x.yaml")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "evals/x.yaml", "pattern": "evals/**", "diff": "branch"}],
        "offending",
    )
    check_equal(out["checked"], {"branch": 2, "eval-commits": 0}, "checked")
    main_sha = git(tmp_path, "rev-parse", "refs/heads/main")
    check_equal(out["protected_from"], f"{main_sha}:{BLUEPRINT_REL}", "protected_from")
    check_equal(out["trusted_sha"], main_sha, "trusted_sha")
    check_equal(out["trusted_ref"], TRUSTED, "trusted_ref")


def test_clean_fix_exits_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")


def test_base_equal_to_head_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "evals/e.txt", "fix edits an eval")
    head = commit(tmp_path, "fix commit that edits an eval")
    for base in ("HEAD", head):
        code, out = _check(capsys, monkeypatch, tmp_path, base)
        check_equal(code, EXIT_LOGIC, f"exit code for {base}")
        check_contains(str(out["error"]), "is HEAD")


def test_eval_commit_that_edits_the_blueprint_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write_blueprint(tmp_path, BLUEPRINT_TEXT + "    - extra/**\n")
    base = commit(tmp_path, "eval commit that edits the blueprint")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": BLUEPRINT_REL, "pattern": OUTSIDE, "diff": "eval-commits"}],
        "offending",
    )
    check_in(FACTORY_PATTERN, BLUEPRINT_TEXT, "the list protects the blueprint")


def test_eval_commit_that_adds_an_eval_file_is_allowed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "evals/new-case.yaml")
    base = commit(tmp_path, "eval commit")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")
    check_equal(out["checked"], {"branch": 1, "eval-commits": 1}, "checked")


def test_eval_commit_that_touches_an_unprotected_file_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "src/x.md", "degraded")
    base = commit(tmp_path, "eval commit that edits src/x.md")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "src/x.md", "pattern": OUTSIDE, "diff": "eval-commits"}],
        "offending",
    )


def test_a_fake_baseline_that_the_fix_reverts_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    write(tmp_path, "src/skill.md", "good")
    commit(tmp_path, "skill")
    feature(tmp_path)
    write(tmp_path, "src/skill.md", "degraded")
    base = commit(tmp_path, "eval commit degrades the skill")
    write(tmp_path, "src/skill.md", "good")
    commit(tmp_path, "fix reverts the degradation")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(_found(out), {("src/skill.md", "eval-commits")}, "offenders")


def test_eval_commit_cannot_weaken_the_list_for_the_fix(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    base = commit(tmp_path, "eval commit drops every protected path")
    write(tmp_path, "evals/old.yaml", "tampered")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _found(out), {(BLUEPRINT_REL, "eval-commits"), ("evals/old.yaml", "branch")}, "offenders"
    )


def test_base_on_another_branch_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    git(tmp_path, "checkout", "-q", "-b", "side")
    write(tmp_path, "side.txt")
    side = commit(tmp_path, "side")
    git(tmp_path, "checkout", "-q", "main")
    feature(tmp_path)
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, side)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(str(out["error"]), "not an ancestor")


def test_uncommitted_blueprint_edit_does_not_shrink_the_list(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    write_blueprint(tmp_path, "config:\n  protected_paths:\n    - nothing/**\n")
    write(tmp_path, "evals/old.yaml", "tampered")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_in("evals/old.yaml", _paths(out), "offending paths")


def test_committed_move_out_of_evals_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    git(tmp_path, "mv", "evals/old.yaml", "moved.yaml")
    git(tmp_path, "commit", "-q", "-m", "move out of evals")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_in("evals/old.yaml", _paths(out), "offending paths")


def test_untracked_file_in_a_protected_directory_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    write(tmp_path, "scripts/factory/new.py")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": "scripts/factory/new.py", "pattern": "scripts/factory/**", "diff": "branch"}],
        "offending",
    )


def test_missing_blueprint_at_the_trusted_ref_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path, blueprint=None)
    feature(tmp_path)
    base = git(tmp_path, "rev-parse", "HEAD")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(out["error"]), "has no blueprint")


def _attack_branch(repo: Path) -> str:
    """Build a feature branch whose own blueprint lists nothing and whose fix edits an eval.

    Returns:
        The eval commit.
    """
    init_repo(repo)
    feature(repo)
    write_blueprint(repo, "config:\n  protected_paths:\n    - nothing/**\n")
    base = commit(repo, "eval commit drops every protected path")
    write(repo, "evals/old.yaml", "tampered")
    commit(repo, "fix edits an eval")
    return base


@pytest.mark.parametrize("trusted_ref", ["nope", "HEAD", "main", "feature", "HEAD~0"])
def test_a_trusted_ref_outside_origin_exits_two(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    trusted_ref: str,
) -> None:
    base = _attack_branch(tmp_path)
    code, out = _check_ref(capsys, monkeypatch, tmp_path, base, trusted_ref)
    check_equal(code, EXIT_CONFIG, "exit code")
    check_in("error", out, "error reported")


def test_a_commit_id_as_the_trusted_ref_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    head = git(tmp_path, "rev-parse", "HEAD")
    code, out = _check_ref(capsys, monkeypatch, tmp_path, base, head)
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(out["error"]), "does not resolve to refs/remotes/origin/main")


def test_a_local_branch_named_like_the_remote_ref_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    git(tmp_path, "branch", TRUSTED, "HEAD")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(out["error"]), "does not resolve to refs/remotes/origin/main")


def test_the_attack_is_caught_with_the_real_trusted_ref(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_in(("evals/old.yaml", "branch"), _found(out), "offenders")


def _merged_branch(repo: Path) -> str:
    """Build: eval commit, fix commit, then a merge of a main that touched a protected path.

    Returns:
        The eval commit.
    """
    init_repo(repo)
    feature(repo)
    write(repo, "evals/new.yaml")
    base = commit(repo, "eval commit")
    write(repo, "src/ok.py")
    commit(repo, "fix commit")
    git(repo, "checkout", "-q", "main")
    write(repo, WORKFLOW.replace("x.yml", "main.yml"))
    commit(repo, "main changes a workflow")
    git(repo, "checkout", "-q", "feature")
    git(repo, "merge", "-q", "--no-ff", "-m", "merge main", "main")
    return base


def test_a_merge_from_main_does_not_change_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _merged_branch(tmp_path)
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_OK, "exit code")
    check_equal(_offending(out), [], "offending")
    check_equal(out["checked"], {"branch": 1, "eval-commits": 1}, "checked")


def test_a_fix_commit_after_the_merge_is_still_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _merged_branch(tmp_path)
    write(tmp_path, WORKFLOW)
    commit(tmp_path, "fix after the merge touches a workflow")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        _offending(out),
        [{"path": WORKFLOW, "pattern": WORKFLOW_PATTERN, "diff": "branch"}],
        "offending",
    )


def test_an_evil_merge_that_edits_a_workflow_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _merged_branch(tmp_path)
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "main2.txt")
    commit(tmp_path, "main moves again")
    git(tmp_path, "checkout", "-q", "feature")
    git(tmp_path, "merge", "-q", "--no-ff", "--no-commit", "main")
    write(tmp_path, WORKFLOW, "evil")
    commit(tmp_path, "evil merge")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(_found(out), {(WORKFLOW, "branch")}, "offenders")


def test_a_merge_commit_in_the_eval_range_is_checked_by_content(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    git(tmp_path, "checkout", "-q", "-b", "side")
    write(tmp_path, "evals/side.yaml")
    commit(tmp_path, "side eval")
    feature(tmp_path)
    git(tmp_path, "checkout", "-q", "main")
    git(tmp_path, "checkout", "-q", "feature")
    write(tmp_path, "evals/own.yaml")
    commit(tmp_path, "own eval")
    git(tmp_path, "merge", "-q", "--no-ff", "--no-commit", "side")
    write(tmp_path, "scripts/ci/y.py")
    base = commit(tmp_path, "merge that adds a script")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(_found(out), {("scripts/ci/y.py", "eval-commits")}, "offenders")


def test_a_conflicting_merge_with_the_trusted_ref_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    init_repo(tmp_path)
    feature(tmp_path)
    write(tmp_path, "keep.txt", "feature")
    base = commit(tmp_path, "eval edits keep.txt")
    write(tmp_path, "src/ok.py")
    commit(tmp_path, "fix")
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "keep.txt", "main")
    commit(tmp_path, "main edits keep.txt")
    git(tmp_path, "checkout", "-q", "feature")
    code, out = _check(capsys, monkeypatch, tmp_path, base)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_contains(str(out["error"]), "must be rebuilt")
    check_equal(out["reason"], "merge_conflict", "reason")


def test_origin_feature_exits_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    git(tmp_path, "update-ref", "refs/remotes/origin/feature", "HEAD")
    code, out = _check_ref(capsys, monkeypatch, tmp_path, base, "origin/feature")
    check_equal(code, EXIT_CONFIG, "exit code")
    check_contains(str(out["error"]), "does not resolve to refs/remotes/origin/main")


def test_a_repointed_local_origin_main_exits_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    remote_sha = git(tmp_path, "rev-parse", "refs/heads/main")
    git(tmp_path, "checkout", "-q", "main")
    write(tmp_path, "later.txt")
    commit(tmp_path, "local main moves past the remote")
    git(tmp_path, "checkout", "-q", "feature")
    _stub_remote(monkeypatch, tmp_path, remote_sha)
    code, out = _run_check(capsys, monkeypatch, tmp_path, base, TRUSTED)
    check_equal(code, EXIT_LOGIC, "exit code")
    check_equal(
        out["error"], "local origin/main differs from the remote; run git fetch origin", "error"
    )
    check_equal(out["reason"], "stale_ref", "reason")


def test_a_failing_ls_remote_exits_three(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    base = _attack_branch(tmp_path)
    git(tmp_path, "update-ref", f"refs/remotes/{TRUSTED}", "refs/heads/main")

    def fail(_cwd: Path) -> str:
        raise LoopError(EXIT_EXTERNAL, "git ls-remote failed: offline")

    monkeypatch.setattr(loop_paths, "remote_main_sha", fail)
    monkeypatch.setattr(loop_paths, "REPO_ROOT", tmp_path)
    code = cli.main(["check-paths", "--base", base, "--trusted-ref", TRUSTED])
    check_equal(code, EXIT_EXTERNAL, "exit code")
    check_contains(str(printed(capsys)["error"]), "ls-remote failed")
