"""Merge-path scenarios for a PR that edits a count baseline (issue #7896).

Each scenario drives a real entry point (``merge_pr.py``,
``set_pr_auto_merge.py``, ``test_pr_merge_ready.py``) with GitHub replaced at
the ``subprocess.run`` boundary, and at ``gh_graphql`` for the last two. The
fake answers ``compare`` from a real git repository, so "behind" is what git
says and not a number the test chose.

The file imports only the entry points, so it also runs on a commit that
predates the gate. That is how the before number in the PR was measured.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

if TYPE_CHECKING:
    from pathlib import Path

_SCRIPTS = ".claude/skills/github/scripts/pr"
# Private names: other test files patch the plain ones by name.
_merge = import_skill_script(f"{_SCRIPTS}/merge_pr.py", "merge_pr_scenarios")
_auto = import_skill_script(f"{_SCRIPTS}/set_pr_auto_merge.py", "set_pr_auto_merge_scenarios")
_ready = import_skill_script(f"{_SCRIPTS}/test_pr_merge_ready.py", "merge_ready_scenarios")

_REAL_RUN = _merge.subprocess.run
_Completed = _merge.subprocess.CompletedProcess

_COUNT_BASELINE = "scripts/ci/subprocess_encoding_count_baseline.txt"
_PR = 7762


def _git(repo: Path, *args: str) -> str:
    result = _REAL_RUN(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(repo), *args],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=30,
    )
    return result.stdout.strip()


def _commit(repo: Path, path: str, text: str) -> str:
    target = repo / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "--no-gpg-sign", "-m", f"edit {path}")
    return _git(repo, "rev-parse", "HEAD")


class _GitHub:
    """Answer the ``gh`` calls of the merge scripts from a real repository."""

    def __init__(self, repo: Path, head: str, *, files=None, compare_fails=False, hidden=0):
        self._repo = repo
        self._head = head
        self._compare_fails = compare_fails
        names = _git(repo, "diff", "--name-only", f"main...{head}").splitlines()
        self._files = files if files is not None else [{"filename": name} for name in names]
        self._changed_files = len(self._files) + hidden
        self.merged = False
        self.auto_enabled = False

    def __call__(self, cmd, **_kwargs):
        argv = [str(part) for part in cmd]
        verb = " ".join(argv[:3])
        self.merged = self.merged or verb == "gh pr merge"
        if verb.startswith("gh pr "):
            return self._ok(self._pr_view())
        endpoint = next((part for part in argv if part.startswith("repos/")), "")
        if "/compare/" in endpoint:
            return self._compare(endpoint)
        path, _, query = endpoint.partition("?")
        if query:
            expect(path.endswith(f"/pulls/{_PR}/files"), f"unexpected command: {argv!r}")
            return self._ok(self._files if "page=1" in query.split("&") else [])
        expect(path.endswith(f"/pulls/{_PR}"), f"unexpected command: {argv!r}")
        return self._ok(self._pull())

    @staticmethod
    def _ok(body):
        stdout = body if isinstance(body, str) else json.dumps(body)
        return _Completed([], 0, stdout=stdout, stderr="")

    def _pr_view(self) -> dict:
        return {
            "state": "MERGED" if self.merged else "OPEN",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefName": "feature",
            "headRefOid": self._head,
            "mergeCommit": {"oid": "c" * 40} if self.merged else None,
            "mergedBy": {"login": "octocat"} if self.merged else None,
            "autoMergeRequest": None,
        }

    def _pull(self) -> dict:
        return {
            "number": _PR,
            "changed_files": self._changed_files,
            "base": {"ref": "main"},
            "head": {"sha": self._head},
        }

    def _compare(self, endpoint: str):
        if self._compare_fails:
            return _Completed([], 1, stdout="", stderr="HTTP 502")
        base, _, head = endpoint.rpartition("/compare/")[2].partition("...")
        behind = int(_git(self._repo, "rev-list", "--count", f"{head}..{base}"))
        return self._ok({"behind_by": behind})

    def graphql(self, query, *_args, **_kwargs):
        if "enablePullRequestAutoMerge" in query:
            self.auto_enabled = True
            request = {"enabledAt": "2026-12-24T00:00:00Z", "mergeMethod": "SQUASH"}
            pull = {"id": "PR_x", "number": _PR, "autoMergeRequest": request}
            return {"enablePullRequestAutoMerge": {"pullRequest": pull}}
        rollup = {
            "contexts": {
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [
                    {
                        "__typename": "CheckRun",
                        "name": "Check whole-tree count ratchets (blocking)",
                        "status": "COMPLETED",
                        "conclusion": "SUCCESS",
                        "isRequired": True,
                    }
                ],
            }
        }
        pull = {
            "id": "PR_x",
            "number": _PR,
            "state": "OPEN",
            "isDraft": False,
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefOid": self._head,
            "baseRefName": "main",
            "baseRepository": {"defaultBranchRef": {"name": "main"}},
            "autoMergeRequest": None,
            "reviewThreads": {
                "totalCount": 0,
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [],
            },
            "commits": {"nodes": [{"commit": {"oid": self._head, "statusCheckRollup": rollup}}]},
        }
        return {"repository": {"pullRequest": pull}}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    # The issue's shape: main records 223 before the branch point.
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, _COUNT_BASELINE, "223\n")
    _commit(tmp_path, "scripts/validation/portability_baseline.json", '{"a.md": 5}\n')
    return tmp_path


# Edit ``path`` on a branch; optionally land two violations on main after it.
def _branch(repo: Path, path: str, text: str, *, main_moves: bool) -> str:
    _git(repo, "checkout", "-q", "-b", "feature")
    head = _commit(repo, path, text)
    _git(repo, "checkout", "-q", "main")
    if main_moves:
        _commit(repo, "first_violation.py", "subprocess.run(x, encoding='utf-8')\n")
        _commit(repo, "second_violation.py", "subprocess.run(y, encoding='utf-8')\n")
    return head


def _run_merge(gh: _GitHub, capsys, *flags: str) -> tuple[int, dict]:
    argv = ["--owner", "o", "--repo", "r", "--pull-request", str(_PR), "--strategy", "squash"]
    with (
        patch.object(_merge, "assert_gh_authenticated"),
        patch("subprocess.run", side_effect=_passthrough_git(gh)),
    ):
        try:
            code = _merge.main([*argv, "--output-format", "json", *flags])
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, json.loads(capsys.readouterr().out)


def _run_auto(gh: _GitHub) -> int:
    argv = ["--owner", "o", "--repo", "r", "--pull-request", str(_PR), "--enable"]
    with (
        patch.object(_auto, "assert_gh_authenticated"),
        patch.object(_auto, "gh_graphql", side_effect=gh.graphql),
        patch("subprocess.run", side_effect=_passthrough_git(gh)),
    ):
        try:
            return int(_auto.main([*argv, "--merge-method", "SQUASH"]))
        except SystemExit as exc:
            return int(exc.code or 0)


def _run_ready(gh: _GitHub) -> dict:
    with (
        patch.object(_ready, "gh_graphql", side_effect=gh.graphql),
        patch.object(_ready, "fetch_ruleset_required_contexts", return_value=set()),
        patch.object(_ready, "_load_advisory_agent_workflows", return_value=frozenset()),
        patch("subprocess.run", side_effect=_passthrough_git(gh)),
    ):
        return _ready.check_merge_readiness("o", "r", _PR)


# Route ``gh`` to the fake and let real ``git`` calls through.
def _passthrough_git(gh: _GitHub):
    def run(cmd, **kwargs):
        if str(cmd[0]) == "git":
            return _REAL_RUN(cmd, **kwargs)
        return gh(cmd, **kwargs)

    return run


# Every case here must be refused: the merge could leave main red.


def test_blocks_direct_merge_of_the_issue_case(repo, capsys):
    """223 lowered to 218, main gains 2 violations after the branch point."""
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
    code, body = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))
    message = body["Error"]["Message"]
    expect(_COUNT_BASELINE in message, message)
    expect("2 commit(s) behind main" in message, message)


def test_blocks_dry_run_does_not_promise_the_merge(repo, capsys):
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
    code, _ = _run_merge(gh, capsys, "--dry-run")
    expect_equal(code, 100)


def test_blocks_merge_pr_auto(repo, capsys):
    """Queued while fresh: main can still move before GitHub lands it."""
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
    code, _ = _run_merge(gh, capsys, "--auto")
    expect_equal((code, gh.merged), (100, False))


def test_blocks_set_pr_auto_merge(repo):
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
    expect_equal((_run_auto(gh), gh.auto_enabled), (3, False))


def test_blocks_readiness_reports_behind(repo):
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
    result = _run_ready(gh)
    expect_equal((result["CanMerge"], result["Tier"]), (False, "BEHIND"))


def test_blocks_per_file_json_baseline(repo, capsys):
    path = "scripts/validation/portability_baseline.json"
    gh = _GitHub(repo, _branch(repo, path, '{"a.md": 3}\n', main_moves=True))
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))


def test_blocks_baseline_renamed_away(repo, capsys):
    head = _branch(repo, "ceiling.txt", "218\n", main_moves=True)
    renamed = [{"filename": "ceiling.txt", "previous_filename": _COUNT_BASELINE}]
    gh = _GitHub(repo, head, files=renamed)
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))


def test_blocks_truncated_file_list_counts_as_an_edit(repo, capsys):
    head = _branch(repo, "app.py", "x = 1\n", main_moves=True)
    gh = _GitHub(repo, head, hidden=1)
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))


def test_blocks_unreadable_compare_fails_closed(repo, capsys):
    head = _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True)
    gh = _GitHub(repo, head, compare_fails=True)
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (3, False))


# Every case here must still merge, or the gate taxes unrelated PRs.


def test_allows_fresh_baseline_edit_merges(repo, capsys):
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (0, True))


def test_allows_behind_without_a_baseline_edit_merges(repo, capsys):
    gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (0, True))


def test_allows_behind_edit_of_baseline_code_merges(repo, capsys):
    path = "scripts/baseline_report.py"
    gh = _GitHub(repo, _branch(repo, path, "x = 1\n", main_moves=True))
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (0, True))


def test_allows_auto_merge_without_a_baseline_edit_is_enabled(repo):
    gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
    expect_equal((_run_auto(gh), gh.auto_enabled), (0, True))


def test_allows_readiness_of_a_behind_pr_without_a_baseline_edit(repo):
    gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
    result = _run_ready(gh)
    expect_equal((result["CanMerge"], result["Tier"]), (True, "T1"))


def test_allows_readiness_of_a_fresh_baseline_edit(repo):
    gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
    result = _run_ready(gh)
    expect_equal((result["CanMerge"], result["Tier"]), (True, "T1"))


_BOTTOM = _PR - 1
_STACK_REFUSAL = (
    "GraphQL: This pull request is part of a stack and must be merged using the "
    "asynchronous merge REST API."
)


class _StackGitHub(_GitHub):
    """PR 7761 targets main and PR 7762 targets its branch; GitHub calls it a stack."""

    def __init__(self, repo: Path, bottom: str, top: str, middle: str = ""):
        super().__init__(repo, top)
        self.unreadable = "(nothing)"
        self._members = {_BOTTOM: ("main", bottom), _PR: ("bottom", top)}
        if middle:
            self._members = {
                _BOTTOM - 1: ("main", bottom),
                _BOTTOM: ("bottom", middle),
                _PR: ("middle", top),
            }

    def __call__(self, cmd, **kwargs):
        argv = [str(part) for part in cmd]
        endpoint = next((part for part in argv if part.startswith("repos/")), "")
        if argv[:3] == ["gh", "pr", "merge"]:
            return _Completed([], 1, stdout="", stderr=_STACK_REFUSAL)
        if endpoint.endswith(self.unreadable):
            return _Completed([], 1, stdout="", stderr="HTTP 502")
        if argv[0] != "gh":
            return self._ok("")  # the per-member readiness gate passes
        if "-X" in argv:
            self.merged = True
            return self._ok({"status": "merged", "details": {"message": "merged", "uuid": "u"}})
        answer = self._stack_answer(endpoint)
        return self._ok(answer) if answer else super().__call__(cmd, **kwargs)

    def _stack_answer(self, endpoint: str):
        answers: dict = {"/stacks/9": {"pull_requests": [self._member(n) for n in self._members]}}
        for number, (base, head) in self._members.items():
            names = _git(self._repo, "diff", "--name-only", f"{base}...{head}").splitlines()
            answers[f"/pulls/{number}/files"] = [{"filename": name} for name in names]
            answers[f"/pulls/{number}"] = {
                "base": {"ref": base},
                "changed_files": 1,
                "head": {"sha": head},
                "stack": {"number": 9, "position": 2, "size": 2},
            }
        path = endpoint.partition("?")[0]
        return next((body for tail, body in answers.items() if path.endswith(tail)), None)

    def _member(self, number: int) -> dict:
        state = "closed" if self.merged else "open"
        merged_at = "2026-12-24T00:00:00Z" if self.merged else None
        head = {"ref": f"b{number}", "sha": self._members[number][1]}
        return {"number": number, "state": state, "merged_at": merged_at, "head": head}


# The bottom PR edits only code; the top PR lowers the baseline on top of it.
def _stack(repo: Path, *, main_moves: bool) -> _StackGitHub:
    _git(repo, "checkout", "-q", "-b", "bottom")
    bottom = _commit(repo, "app.py", "x = 1\n")
    _git(repo, "checkout", "-q", "-b", "top")
    top = _commit(repo, _COUNT_BASELINE, "218\n")
    _git(repo, "checkout", "-q", "main")
    if main_moves:
        _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
    return _StackGitHub(repo, bottom, top)


# A stack lands as one tree, so its members are judged together.


def test_blocks_stack_edit_and_staleness_in_different_members_is_blocked(repo, capsys):
    """Each PR passes against its own base, yet the stack lands a stale baseline."""
    gh = _stack(repo, main_moves=True)
    code, body = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))
    message = body["Error"]["Message"]
    expect("1 commit(s) behind main" in message, message)


def test_blocks_stack_push_to_a_lower_member_after_the_top_branched_is_blocked(repo, capsys):
    """Bottom lowers the baseline late; the top, cut earlier, adds a violation."""
    _git(repo, "checkout", "-q", "-b", "bottom")
    _commit(repo, "app.py", "x = 1\n")
    _git(repo, "checkout", "-q", "-b", "top")
    top = _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
    _git(repo, "checkout", "-q", "bottom")
    bottom = _commit(repo, _COUNT_BASELINE, "218\n")
    gh = _StackGitHub(repo, bottom, top)
    code, body = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (100, False))
    message = body["Error"]["Message"]
    expect("1 commit(s) behind PR #7761" in message, message)


@pytest.mark.parametrize("late", ["bottom", "middle"])
def test_blocks_stack_late_push_to_either_lower_member_is_blocked(repo, capsys, late):
    """Three members: the top must hold every lower head, not only one of them."""
    heads = {}
    for name in ("bottom", "middle", "top"):
        _git(repo, "checkout", "-q", "-b", name)
        heads[name] = _commit(repo, f"{name}.py", "x = 1\n")
    _git(repo, "checkout", "-q", late)
    heads[late] = _commit(repo, _COUNT_BASELINE, "218\n")
    gh = _StackGitHub(repo, heads["bottom"], heads["top"], heads["middle"])
    code, body = _run_merge(gh, capsys)
    number = {"bottom": 7760, "middle": 7761}[late]
    expect_equal((code, gh.merged), (100, False))
    message = body["Error"]["Message"]
    expect(f"behind PR #{number}, so" in message, message)


def test_blocks_unreadable_stack_member_is_blocked(repo, capsys):
    """The target answers, then the lookup of the member below it fails."""
    gh = _stack(repo, main_moves=False)
    gh.unreadable = f"/pulls/{_BOTTOM}"
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (3, False))


def test_allows_behind_stack_without_a_baseline_edit_merges(repo, capsys):
    _git(repo, "checkout", "-q", "-b", "bottom")
    bottom = _commit(repo, "app.py", "x = 1\n")
    _git(repo, "checkout", "-q", "-b", "top")
    top = _commit(repo, "more.py", "y = 1\n")
    _git(repo, "checkout", "-q", "main")
    _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
    gh = _StackGitHub(repo, bottom, top)
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (0, True))


def test_allows_fresh_stack_merges(repo, capsys):
    gh = _stack(repo, main_moves=False)
    code, _ = _run_merge(gh, capsys)
    expect_equal((code, gh.merged), (0, True))
