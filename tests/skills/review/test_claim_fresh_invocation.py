"""Stored record for the one fresh ``/review`` invocation per brief.

The ``/review`` loop bound allows one fresh invocation per brief after a round 5
that ends short of ``PASS``. Before ``claim_fresh_invocation.py``, only the
caller's own context knew whether it used that invocation, so a caller that lost
its context could start another one. These tests build real git repositories:
a second claim, a linked worktree, and parallel claimers all see one record, and
the script finds the same common directory that ``git rev-parse`` reports. The
contract tests check that the skill, its resources, and the docs page state the
same rule.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import TypeVar

import pytest

TESTS_SKILLS_DIR = str(Path(__file__).resolve().parents[1])
PROJECT_ROOT = Path(__file__).resolve().parents[3]
if TESTS_SKILLS_DIR not in sys.path:
    sys.path.insert(0, TESTS_SKILLS_DIR)

from claude_skills_import import import_skill_script
from codeql_repo_fixture import git

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")

SKILL_DIR = PROJECT_ROOT / ".claude" / "skills" / "review"
SHA256_HEX_LENGTH = 64
PARALLEL_CLAIMERS = 8
REFTABLE_MIN_GIT = (2, 45)
_T = TypeVar("_T")

mod = import_skill_script(
    ".claude/skills/review/scripts/claim_fresh_invocation.py",
    module_name="claim_fresh_invocation",
)


def _expect(actual: _T, expected: _T) -> None:
    if actual != expected:
        pytest.fail(f"expected {expected!r}, got {actual!r}")


def _expect_in(needle: str, haystack: str) -> None:
    if needle not in haystack:
        pytest.fail(f"expected {needle!r} in {haystack!r}")


def _expect_not_in(needle: str, haystack: str) -> None:
    if needle in haystack:
        pytest.fail(f"did not expect {needle!r} in {haystack!r}")


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, dict[str, str], str]:
    code = mod.main(list(args))
    out = capsys.readouterr()
    payload = json.loads(out.out) if out.out.strip() else {}
    return code, payload, out.err


def _git_version(cwd: Path) -> tuple[int, int]:
    found = re.search(r"(\d+)\.(\d+)", git(cwd, "--version"))
    if found is None:
        pytest.fail("cannot read the git version")
    return int(found.group(1)), int(found.group(2))


@pytest.fixture(autouse=True)
def _ceiling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop discovery at ``tmp_path`` so no test can reach this checkout's ``.git``."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    monkeypatch.delenv("GIT_DIR", raising=False)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "feat/brief-a")
    (path / "a.txt").write_text("a\n", encoding="utf-8")
    git(path, "add", "a.txt")
    git(path, "commit", "-q", "-m", "init")
    return path


def _common_dir_from_git(cwd: Path) -> Path:
    return Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")).resolve()


def test_first_claim_records_and_exits_zero(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, payload, _ = _cli(capsys, "claim", "--repo", str(repo))
    _expect(code, mod.EXIT_OK)
    _expect(payload["result"], "claimed")
    _expect(payload["key"], "feat/brief-a")
    if not Path(payload["path"]).is_file():
        pytest.fail(f"no record file at {payload['path']}")
    _expect(Path(payload["path"]).parent, (repo / ".git" / mod.RECORD_DIR).resolve())


def test_second_claim_sees_used_and_exits_one(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, first, _ = _cli(capsys, "claim", "--repo", str(repo))
    code, payload, _ = _cli(capsys, "claim", "--repo", str(repo))
    _expect(code, mod.EXIT_USED)
    _expect(payload["result"], "used")
    _expect(payload["record"], f"key: feat/brief-a\nat: {first['at']}\n")


def test_claim_survives_new_commits_on_the_brief(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    (repo / "b.txt").write_text("b\n", encoding="utf-8")
    git(repo, "add", "b.txt")
    git(repo, "commit", "-q", "-m", "fix findings")
    _expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_USED)


def test_claim_from_a_subdirectory_uses_the_same_record(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = repo / "deep" / "dir"
    sub.mkdir(parents=True)
    _cli(capsys, "claim", "--repo", str(repo))
    _expect(_cli(capsys, "claim", "--repo", str(sub))[0], mod.EXIT_USED)


def test_linked_worktree_shares_the_record(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    other = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "other", str(other))
    code, payload, _ = _cli(capsys, "claim", "--key", "feat/brief-a", "--repo", str(other))
    _expect(code, mod.EXIT_USED)
    _expect(payload["result"], "used")


def test_linked_worktree_default_key_is_its_own_branch(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "feat/brief-b", str(other))
    code, payload, _ = _cli(capsys, "claim", "--repo", str(other))
    _expect(code, mod.EXIT_OK)
    _expect(payload["key"], "feat/brief-b")


@pytest.mark.parametrize("where", ["root", "subdir", "worktree"])
def test_common_dir_matches_git(repo: Path, tmp_path: Path, where: str) -> None:
    target = repo
    if where == "subdir":
        target = repo / "sub"
        target.mkdir()
    elif where == "worktree":
        target = tmp_path / "wt"
        git(repo, "worktree", "add", "-q", "-b", "w", str(target))
    found = mod.find_git_dir(target)
    if found is None:
        pytest.fail(f"no git dir found for {target}")
    _expect(found, Path(git(target, "rev-parse", "--absolute-git-dir")).resolve())
    _expect(mod.common_dir(found), _common_dir_from_git(target))


def test_gitdir_file_without_commondir_is_its_own_common_dir(tmp_path: Path) -> None:
    store = tmp_path / "modules" / "child"
    child = tmp_path / "child"
    store.parent.mkdir()
    git(tmp_path, "init", "-q", "--separate-git-dir", str(store), str(child))
    found = mod.find_git_dir(child)
    if found is None:
        pytest.fail("no git dir found")
    _expect(found, store.resolve())
    _expect(mod.common_dir(found), _common_dir_from_git(child))


def test_git_dir_environment_is_honored(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_DIR", str(repo / ".git"))
    _expect(mod.find_git_dir(tmp_path), (repo / ".git").resolve())


def test_parallel_claimers_get_exactly_one_zero(repo: Path) -> None:
    common = mod.common_dir(repo / ".git")
    with ThreadPoolExecutor(max_workers=PARALLEL_CLAIMERS) as pool:
        results = list(
            pool.map(lambda _i: mod.claim(common, "feat/brief-a"), range(PARALLEL_CLAIMERS))
        )
    codes = sorted(code for code, _ in results)
    _expect(codes, [mod.EXIT_OK] + [mod.EXIT_USED] * (PARALLEL_CLAIMERS - 1))


def test_other_brief_has_its_own_record(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    _expect(_cli(capsys, "claim", "--key", "feat/brief-b", "--repo", str(repo))[0], mod.EXIT_OK)


def test_nested_key_names_do_not_collide(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _expect(_cli(capsys, "claim", "--key", "fix", "--repo", str(repo))[0], mod.EXIT_OK)
    _expect(_cli(capsys, "claim", "--key", "fix/foo", "--repo", str(repo))[0], mod.EXIT_OK)
    _expect(_cli(capsys, "claim", "--key", "fix", "--repo", str(repo))[0], mod.EXIT_USED)


def test_unborn_branch_has_a_default_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = tmp_path / "empty"
    git(tmp_path, "init", "-q", "-b", "main", str(empty))
    code, payload, _ = _cli(capsys, "claim", "--repo", str(empty))
    _expect(code, mod.EXIT_OK)
    _expect(payload["key"], "main")


def test_detached_head_without_key_exits_two(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(repo, "checkout", "-q", "--detach")
    code, payload, err = _cli(capsys, "claim", "--repo", str(repo))
    _expect(code, mod.EXIT_CONFIG)
    _expect(payload, {})
    _expect_in("no brief key", err)


def test_detached_head_with_key_claims(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(repo, "checkout", "-q", "--detach")
    _expect(_cli(capsys, "claim", "--key", "brief-42", "--repo", str(repo))[0], mod.EXIT_OK)


def test_reftable_head_stub_is_no_key(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    if _git_version(tmp_path) < REFTABLE_MIN_GIT:
        pytest.skip("git is too old to create a reftable repository")
    table = tmp_path / "table"
    git(tmp_path, "init", "-q", "--ref-format=reftable", "-b", "feat/x", str(table))
    code, _, err = _cli(capsys, "claim", "--repo", str(table))
    _expect(code, mod.EXIT_CONFIG)
    _expect_in("reftable", err)


def test_blank_key_exits_two(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = _cli(capsys, "claim", "--key", "   ", "--repo", str(repo))
    _expect(code, mod.EXIT_CONFIG)
    _expect_in("no brief key", err)


def test_not_a_repository_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    code, _, err = _cli(capsys, "claim", "--key", "x", "--repo", str(plain))
    _expect(code, mod.EXIT_CONFIG)
    _expect_in("not inside a git repository", err)


def test_ceiling_stops_discovery(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = repo / "sub"
    sub.mkdir()
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(repo))
    _expect(_cli(capsys, "claim", "--key", "x", "--repo", str(sub))[0], mod.EXIT_CONFIG)


def test_unknown_action_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as excinfo:
        mod.main(["status"])
    _expect(excinfo.value.code, mod.EXIT_CONFIG)


def test_reset_removes_record_and_allows_a_new_claim(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    code, payload, _ = _cli(capsys, "reset", "--repo", str(repo))
    _expect(code, mod.EXIT_OK)
    _expect(payload["result"], "removed")
    _expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_OK)


def test_reset_without_record_reports_absent(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, payload, _ = _cli(capsys, "reset", "--key", "never-claimed", "--repo", str(repo))
    _expect(code, mod.EXIT_OK)
    _expect(payload["result"], "absent")


def test_reset_touches_only_its_key(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _cli(capsys, "claim", "--key", "a", "--repo", str(repo))
    _cli(capsys, "claim", "--key", "b", "--repo", str(repo))
    _cli(capsys, "reset", "--key", "a", "--repo", str(repo))
    _expect(_cli(capsys, "claim", "--key", "b", "--repo", str(repo))[0], mod.EXIT_USED)


def test_reset_on_detached_head_without_key_exits_two(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    git(repo, "checkout", "-q", "--detach")
    code, _, err = _cli(capsys, "reset", "--repo", str(repo))
    _expect(code, mod.EXIT_CONFIG)
    _expect_in("no brief key", err)
    _expect(_cli(capsys, "claim", "--key", "feat/brief-a", "--repo", str(repo))[0], mod.EXIT_USED)


def test_unwritable_record_directory_exits_three(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".git" / mod.RECORD_DIR).write_text("not a directory\n", encoding="utf-8")
    code, payload, err = _cli(capsys, "claim", "--repo", str(repo))
    _expect(code, mod.EXIT_EXTERNAL)
    _expect(payload, {})
    _expect_in("record state unknown", err)


def test_undeletable_record_exits_three(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mod.record_path(repo / ".git", "feat/brief-a").mkdir(parents=True)
    code, _, err = _cli(capsys, "reset", "--repo", str(repo))
    _expect(code, mod.EXIT_EXTERNAL)
    _expect_in("record state unknown", err)


def test_record_name_is_a_hash_of_the_key(tmp_path: Path) -> None:
    path = mod.record_path(tmp_path, "fix/../weird key~^:")
    _expect(path.parent, tmp_path / mod.RECORD_DIR)
    _expect(len(path.name), SHA256_HEX_LENGTH)


def test_rendered_skill_routes_round_five_through_the_claim() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    _expect_in("`claim_fresh_invocation.py claim`: exit 0 starts the one fresh invocation", text)
    _expect_in("or the claim does not exit 0", text)
    _expect_in("| `claim_fresh_invocation.py` (same directory) |", text)
    _expect_not_in("that fresh invocation also ends its round 5", text)


def test_round_cap_resource_lists_every_exit_code() -> None:
    text = (SKILL_DIR / "resources" / "round-cap.md").read_text(encoding="utf-8")
    for code in ("`0`", "`1`", "`2`", "`3`"):
        _expect_in(f"| {code} |", text)
    _expect_not_in("in-invocation tracking, no PR-comment marker", text)
    _expect_in("Only a human checkpoint runs `reset`", text)
    _expect_in("Never invent a key", text)


def test_contract_and_docs_page_escalate_on_any_nonzero_claim() -> None:
    contract = (SKILL_DIR / "resources" / "frozen-finding-contract.md").read_text(encoding="utf-8")
    page = (PROJECT_ROOT / "docs" / "skills" / "review.md").read_text(encoding="utf-8")
    for text in (contract, page):
        _expect_in("or the claim does not exit 0", text)
        _expect_not_in("that fresh invocation also ends its round 5", text)
    _expect_in("| `claim_fresh_invocation.py` |", page)


def test_no_text_still_describes_the_git_ref_design() -> None:
    paths = (
        SKILL_DIR / "resources" / "round-cap.md",
        SKILL_DIR / "resources" / "frozen-finding-contract.md",
        PROJECT_ROOT / "docs" / "skills" / "review.md",
        SKILL_DIR / "scripts" / "claim_fresh_invocation.py",
    )
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for stale in ("refs/review-fresh", "git ref", "reflog", "git failed"):
            _expect_not_in(stale, text)
