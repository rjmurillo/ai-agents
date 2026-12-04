"""Claim and reset behavior of the stored fresh ``/review`` invocation record.

The ``/review`` loop bound allows one fresh invocation per brief after a round 5
that ends short of ``PASS``. Before ``claim_fresh_invocation.py``, only the
caller's own context knew whether it used that invocation, so a caller that lost
its context could start another one. These tests build real git repositories:
a second claim, a linked worktree, and parallel claimers all see one record, and
every failure maps to its documented exit code.
"""

from __future__ import annotations

import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from claim_fresh_helpers import (
    BRANCH,
    expect,
    expect_in,
    git,
    isolate,
    load_script,
    make_repo,
    run_cli,
)

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git CLI not installed")

PARALLEL_CLAIMERS = 8
SHA256_HEX_LENGTH = 64
NOT_UTF8 = b"\xff\xfe\n"

mod = load_script()


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    isolate(tmp_path, monkeypatch)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path)


def _cli(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, dict[str, str], str]:
    return run_cli(mod, capsys, *args)


def test_first_claim_records_and_exits_zero(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, payload, _ = _cli(capsys, "claim", "--repo", str(repo))
    expect(code, mod.EXIT_OK)
    expect(payload["result"], "claimed")
    expect(payload["key"], BRANCH)
    if not Path(payload["path"]).is_file():
        pytest.fail(f"no record file at {payload['path']}")
    expect(Path(payload["path"]).parent, (repo / ".git" / mod.RECORD_DIR).resolve())


def test_second_claim_sees_used_and_exits_one(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, first, _ = _cli(capsys, "claim", "--repo", str(repo))
    code, payload, _ = _cli(capsys, "claim", "--repo", str(repo))
    expect(code, mod.EXIT_USED)
    expect(payload["result"], "used")
    expect(payload["record"], f"key: {BRANCH}\nat: {first['at']}\n")


def test_claim_survives_new_commits_on_the_brief(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    (repo / "b.txt").write_text("b\n", encoding="utf-8")
    git(repo, "add", "b.txt")
    git(repo, "commit", "-q", "-m", "fix findings")
    expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_USED)


def test_claim_from_a_subdirectory_uses_the_same_record(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sub = repo / "deep" / "dir"
    sub.mkdir(parents=True)
    _cli(capsys, "claim", "--repo", str(repo))
    expect(_cli(capsys, "claim", "--repo", str(sub))[0], mod.EXIT_USED)


def test_linked_worktree_shares_the_record(
    repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    other = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "-b", "other", str(other))
    code, payload, _ = _cli(capsys, "claim", "--key", BRANCH, "--repo", str(other))
    expect(code, mod.EXIT_USED)
    expect(payload["result"], "used")


def test_branch_change_gets_a_new_default_key_but_a_named_key_holds(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--key", "brief-7", "--repo", str(repo))
    _cli(capsys, "claim", "--repo", str(repo))
    git(repo, "branch", "-m", BRANCH, "feat/renamed")
    expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_OK)
    expect(_cli(capsys, "claim", "--key", "brief-7", "--repo", str(repo))[0], mod.EXIT_USED)


def test_parallel_claimers_get_exactly_one_zero(repo: Path) -> None:
    common = mod.common_dir(repo / ".git")
    with ThreadPoolExecutor(max_workers=PARALLEL_CLAIMERS) as pool:
        results = list(pool.map(lambda _i: mod.claim(common, BRANCH), range(PARALLEL_CLAIMERS)))
    codes = sorted(code for code, _ in results)
    expect(codes, [mod.EXIT_OK] + [mod.EXIT_USED] * (PARALLEL_CLAIMERS - 1))


def test_other_and_nested_keys_have_their_own_records(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    expect(_cli(capsys, "claim", "--key", "feat/brief-b", "--repo", str(repo))[0], mod.EXIT_OK)
    expect(_cli(capsys, "claim", "--key", "fix", "--repo", str(repo))[0], mod.EXIT_OK)
    expect(_cli(capsys, "claim", "--key", "fix/foo", "--repo", str(repo))[0], mod.EXIT_OK)
    expect(_cli(capsys, "claim", "--key", "fix", "--repo", str(repo))[0], mod.EXIT_USED)


def test_record_name_is_a_hash_of_the_key(tmp_path: Path) -> None:
    path = mod.record_path(tmp_path, "fix/../weird key~^:")
    expect(path.parent, tmp_path / mod.RECORD_DIR)
    expect(len(path.name), SHA256_HEX_LENGTH)


@pytest.mark.parametrize(
    ("argv", "detach"),
    [(["claim"], True), (["claim", "--key", "   "], False), (["reset"], True)],
)
def test_no_key_exits_two(
    repo: Path, capsys: pytest.CaptureFixture[str], argv: list[str], *, detach: bool
) -> None:
    if detach:
        git(repo, "checkout", "-q", "--detach")
    code, payload, err = _cli(capsys, *argv, "--repo", str(repo))
    expect(code, mod.EXIT_CONFIG)
    expect(payload, {})
    expect_in("no brief key", err)


def test_detached_head_with_key_claims(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    git(repo, "checkout", "-q", "--detach")
    expect(_cli(capsys, "claim", "--key", "brief-42", "--repo", str(repo))[0], mod.EXIT_OK)


def test_not_a_repository_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    code, _, err = _cli(capsys, "claim", "--key", "x", "--repo", str(plain))
    expect(code, mod.EXIT_CONFIG)
    expect_in("not inside a git repository", err)


def test_unknown_action_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as excinfo:
        mod.main(["status"])
    expect(excinfo.value.code, mod.EXIT_CONFIG)


def test_reset_removes_record_and_allows_a_new_claim(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _cli(capsys, "claim", "--repo", str(repo))
    code, payload, _ = _cli(capsys, "reset", "--repo", str(repo))
    expect(code, mod.EXIT_OK)
    expect(payload["result"], "removed")
    expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_OK)


def test_reset_without_record_reports_absent(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, payload, _ = _cli(capsys, "reset", "--key", "never-claimed", "--repo", str(repo))
    expect(code, mod.EXIT_OK)
    expect(payload["result"], "absent")


def test_reset_touches_only_its_key(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _cli(capsys, "claim", "--key", "a", "--repo", str(repo))
    _cli(capsys, "claim", "--key", "b", "--repo", str(repo))
    _cli(capsys, "reset", "--key", "a", "--repo", str(repo))
    expect(_cli(capsys, "claim", "--key", "b", "--repo", str(repo))[0], mod.EXIT_USED)


def test_unwritable_record_directory_exits_three(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".git" / mod.RECORD_DIR).write_text("not a directory\n", encoding="utf-8")
    code, payload, err = _cli(capsys, "claim", "--repo", str(repo))
    expect(code, mod.EXIT_EXTERNAL)
    expect(payload, {})
    expect_in("record state unknown", err)


def test_undeletable_record_exits_three(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    mod.record_path(repo / ".git", BRANCH).mkdir(parents=True)
    code, _, err = _cli(capsys, "reset", "--repo", str(repo))
    expect(code, mod.EXIT_EXTERNAL)
    expect_in("record state unknown", err)


def test_record_that_is_not_utf8_exits_three(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = mod.record_path(repo / ".git", BRANCH)
    path.parent.mkdir()
    path.write_bytes(NOT_UTF8)
    code, payload, err = _cli(capsys, "claim", "--repo", str(repo))
    expect(code, mod.EXIT_EXTERNAL)
    expect(payload, {})
    expect_in("record state unknown", err)


def test_head_that_is_not_utf8_exits_three(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / ".git" / "HEAD").write_bytes(b"ref: refs/heads/\xff\n")
    expect(_cli(capsys, "claim", "--repo", str(repo))[0], mod.EXIT_EXTERNAL)
