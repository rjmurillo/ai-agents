"""Merge-path scenarios for a PR that edits a count baseline (issue #7896).

Each scenario drives a real entry point (``merge_pr.py``,
``set_pr_auto_merge.py``, ``test_pr_merge_ready.py``) with GitHub replaced at
the ``subprocess.run`` boundary. The fake answers ``compare`` from a real git
repository, so "behind" is what git says and not a number the test chose.

The file imports only the entry points, so it also runs on a commit that
predates the gate. That is how the before number in the PR was measured.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from tests.skills.claude_skills_import import import_skill_script

_SCRIPTS = ".claude/skills/github/scripts/pr"
# Private names: other test files patch the plain ones by name.
_merge = import_skill_script(f"{_SCRIPTS}/merge_pr.py", "merge_pr_scenarios")
_auto = import_skill_script(f"{_SCRIPTS}/set_pr_auto_merge.py", "set_pr_auto_merge_scenarios")
_ready = import_skill_script(f"{_SCRIPTS}/test_pr_merge_ready.py", "merge_ready_scenarios")

_COUNT_BASELINE = "scripts/ci/subprocess_encoding_count_baseline.txt"
_PR = 7762


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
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
        self.repo = repo
        self.head = head
        self.compare_fails = compare_fails
        names = _git(repo, "diff", "--name-only", f"main...{head}").splitlines()
        self.files = files if files is not None else [{"filename": name} for name in names]
        self.changed_files = len(self.files) + hidden
        self.merged = False
        self.auto_enabled = False

    def __call__(self, cmd, **kwargs):
        argv = [str(part) for part in cmd]
        if argv[0] != "gh":
            raise AssertionError(f"unexpected command: {argv!r}")
        if argv[1:3] == ["pr", "merge"]:
            self.merged = True
            return self._ok("")
        if argv[1:3] == ["pr", "view"]:
            return self._ok(self._pr_view())
        endpoint = next((part for part in argv if part.startswith("repos/")), "")
        if "/compare/" in endpoint:
            return self._compare(endpoint)
        if f"/pulls/{_PR}/files" in endpoint:
            return self._ok(self.files if "page=1" in endpoint.split("&") else [])
        if endpoint.endswith(f"/pulls/{_PR}"):
            return self._ok(self._pull())
        raise AssertionError(f"unexpected gh call: {argv!r}")

    @staticmethod
    def _ok(body) -> subprocess.CompletedProcess[str]:
        stdout = body if isinstance(body, str) else json.dumps(body)
        return subprocess.CompletedProcess([], 0, stdout=stdout, stderr="")

    def _pr_view(self) -> dict:
        return {
            "state": "MERGED" if self.merged else "OPEN",
            "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN",
            "headRefName": "feature",
            "headRefOid": self.head,
            "mergeCommit": {"oid": "c" * 40} if self.merged else None,
            "mergedBy": {"login": "octocat"} if self.merged else None,
            "autoMergeRequest": None,
        }

    def _pull(self) -> dict:
        return {
            "number": _PR,
            "changed_files": self.changed_files,
            "base": {"ref": "main"},
            "head": {"sha": self.head},
        }

    def _compare(self, endpoint: str) -> subprocess.CompletedProcess[str]:
        if self.compare_fails:
            return subprocess.CompletedProcess([], 1, stdout="", stderr="HTTP 502")
        base, _, head = endpoint.split("/compare/")[1].split("?")[0].partition("...")
        behind = int(_git(self.repo, "rev-list", "--count", f"{head}..{base}"))
        return self._ok({"behind_by": behind})

    def graphql(self, query, variables=None):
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
            "headRefOid": self.head,
            "baseRefName": "main",
            "baseRepository": {"defaultBranchRef": {"name": "main"}},
            "autoMergeRequest": None,
            "reviewThreads": {
                "totalCount": 0,
                "pageInfo": {"hasNextPage": False, "endCursor": None},
                "nodes": [],
            },
            "commits": {"nodes": [{"commit": {"oid": self.head, "statusCheckRollup": rollup}}]},
        }
        return {"repository": {"pullRequest": pull}}


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """The issue's shape: main records 223 before the branch point."""
    _git(tmp_path, "init", "-q", "-b", "main")
    _commit(tmp_path, _COUNT_BASELINE, "223\n")
    _commit(tmp_path, "scripts/validation/portability_baseline.json", '{"a.md": 5}\n')
    return tmp_path


def _branch(repo: Path, path: str, text: str, *, main_moves: bool) -> str:
    """Edit ``path`` on a branch; optionally land two violations on main after it."""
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


_REAL_RUN = subprocess.run


def _passthrough_git(gh: _GitHub):
    """Route ``gh`` to the fake and let real ``git`` calls through."""

    def run(cmd, **kwargs):
        if str(cmd[0]) == "git":
            return _REAL_RUN(cmd, **kwargs)
        return gh(cmd, **kwargs)

    return run


class TestStaleBaselineIsBlocked:
    """Every case here leaves main red if the merge goes through."""

    def test_direct_merge_of_the_issue_case(self, repo, capsys):
        """223 lowered to 218, main gains 2 violations after the branch point."""
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
        code, body = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)
        message = body["Error"]["Message"]
        assert _COUNT_BASELINE in message
        assert "2 commit(s) behind main" in message

    def test_dry_run_does_not_promise_the_merge(self, repo, capsys):
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
        code, _ = _run_merge(gh, capsys, "--dry-run")
        assert code == 100

    def test_merge_pr_auto(self, repo, capsys):
        """Queued while fresh: main can still move before GitHub lands it."""
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
        code, _ = _run_merge(gh, capsys, "--auto")
        assert (code, gh.merged) == (100, False)

    def test_set_pr_auto_merge(self, repo):
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
        assert (_run_auto(gh), gh.auto_enabled) == (3, False)

    def test_readiness_reports_behind(self, repo):
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True))
        result = _run_ready(gh)
        assert (result["CanMerge"], result["Tier"]) == (False, "BEHIND")

    def test_per_file_json_baseline(self, repo, capsys):
        path = "scripts/validation/portability_baseline.json"
        gh = _GitHub(repo, _branch(repo, path, '{"a.md": 3}\n', main_moves=True))
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)

    def test_baseline_renamed_away(self, repo, capsys):
        head = _branch(repo, "ceiling.txt", "218\n", main_moves=True)
        renamed = [{"filename": "ceiling.txt", "previous_filename": _COUNT_BASELINE}]
        gh = _GitHub(repo, head, files=renamed)
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)

    def test_truncated_file_list_counts_as_an_edit(self, repo, capsys):
        head = _branch(repo, "app.py", "x = 1\n", main_moves=True)
        gh = _GitHub(repo, head, hidden=1)
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)

    def test_unreadable_compare_fails_closed(self, repo, capsys):
        head = _branch(repo, _COUNT_BASELINE, "218\n", main_moves=True)
        gh = _GitHub(repo, head, compare_fails=True)
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (3, False)


class TestSafeMergeIsNotBlocked:
    """Every case here must still merge, or the gate taxes unrelated PRs."""

    def test_fresh_baseline_edit_merges(self, repo, capsys):
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (0, True)

    def test_behind_without_a_baseline_edit_merges(self, repo, capsys):
        gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (0, True)

    def test_behind_edit_of_baseline_code_merges(self, repo, capsys):
        path = "scripts/baseline_report.py"
        gh = _GitHub(repo, _branch(repo, path, "x = 1\n", main_moves=True))
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (0, True)

    def test_auto_merge_without_a_baseline_edit_is_enabled(self, repo):
        gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
        assert (_run_auto(gh), gh.auto_enabled) == (0, True)

    def test_readiness_of_a_behind_pr_without_a_baseline_edit(self, repo):
        gh = _GitHub(repo, _branch(repo, "app.py", "x = 1\n", main_moves=True))
        result = _run_ready(gh)
        assert (result["CanMerge"], result["Tier"]) == (True, "T1")

    def test_readiness_of_a_fresh_baseline_edit(self, repo):
        gh = _GitHub(repo, _branch(repo, _COUNT_BASELINE, "218\n", main_moves=False))
        result = _run_ready(gh)
        assert (result["CanMerge"], result["Tier"]) == (True, "T1")


class _StackGitHub(_GitHub):
    """PR 7761 targets main and PR 7762 targets its branch; GitHub calls it a stack."""

    _BOTTOM = _PR - 1

    def __init__(self, repo: Path, bottom: str, top: str, middle: str = ""):
        super().__init__(repo, top)
        self.unreadable = ""
        self.members = {self._BOTTOM: ("main", bottom), _PR: ("bottom", top)}
        if middle:
            self.members = {
                self._BOTTOM - 1: ("main", bottom),
                self._BOTTOM: ("bottom", middle),
                _PR: ("middle", top),
            }

    def __call__(self, cmd, **kwargs):
        argv = [str(part) for part in cmd]
        if argv[0] != "gh":
            return self._ok("")  # the per-member readiness gate passes
        if argv[1:3] == ["pr", "merge"]:
            error = (
                "GraphQL: This pull request is part of a stack and must be merged using the "
                "asynchronous merge REST API."
            )
            return subprocess.CompletedProcess([], 1, stdout="", stderr=error)
        endpoint = next((part for part in argv if part.startswith("repos/")), "")
        if self.unreadable and endpoint.endswith(self.unreadable):
            return subprocess.CompletedProcess([], 1, stdout="", stderr="HTTP 502")
        if "-X" in argv:
            self.merged = True
            return self._ok({"status": "merged", "details": {"message": "merged", "uuid": "u"}})
        if "/stacks/" in endpoint:
            return self._ok({"pull_requests": [self._member(n) for n in self.members]})
        for number, (base, head) in self.members.items():
            if f"/pulls/{number}/files" in endpoint:
                names = _git(self.repo, "diff", "--name-only", f"{base}...{head}").splitlines()
                return self._ok([{"filename": name} for name in names])
            if endpoint.endswith(f"/pulls/{number}"):
                pull = {"base": {"ref": base}, "changed_files": 1, "head": {"sha": head}}
                return self._ok({**pull, "stack": {"number": 9, "position": 2, "size": 2}})
        return super().__call__(cmd, **kwargs)

    def _member(self, number: int) -> dict:
        state = "closed" if self.merged else "open"
        merged_at = "2026-12-24T00:00:00Z" if self.merged else None
        head = {"ref": f"b{number}", "sha": self.members[number][1]}
        return {"number": number, "state": state, "merged_at": merged_at, "head": head}


def _stack(repo: Path, *, main_moves: bool) -> _StackGitHub:
    """The bottom PR edits only code; the top PR lowers the baseline on top of it."""
    _git(repo, "checkout", "-q", "-b", "bottom")
    bottom = _commit(repo, "app.py", "x = 1\n")
    _git(repo, "checkout", "-q", "-b", "top")
    top = _commit(repo, _COUNT_BASELINE, "218\n")
    _git(repo, "checkout", "-q", "main")
    if main_moves:
        _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
    return _StackGitHub(repo, bottom, top)


class TestStackLandsAsOneTree:
    def test_edit_and_staleness_in_different_members_is_blocked(self, repo, capsys):
        """Each PR passes against its own base, yet the stack lands a stale baseline."""
        gh = _stack(repo, main_moves=True)
        code, body = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)
        assert "1 commit(s) behind main" in body["Error"]["Message"]

    def test_push_to_a_lower_member_after_the_top_branched_is_blocked(self, repo, capsys):
        """Bottom lowers the baseline late; the top, cut earlier, adds a violation."""
        _git(repo, "checkout", "-q", "-b", "bottom")
        _commit(repo, "app.py", "x = 1\n")
        _git(repo, "checkout", "-q", "-b", "top")
        top = _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
        _git(repo, "checkout", "-q", "bottom")
        bottom = _commit(repo, _COUNT_BASELINE, "218\n")
        gh = _StackGitHub(repo, bottom, top)
        code, body = _run_merge(gh, capsys)
        assert (code, gh.merged) == (100, False)
        assert "1 commit(s) behind PR #7761" in body["Error"]["Message"]

    @pytest.mark.parametrize("late", ["bottom", "middle"])
    def test_late_push_to_either_lower_member_is_blocked(self, repo, capsys, late):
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
        assert (code, gh.merged) == (100, False)
        assert f"behind PR #{number}, so" in body["Error"]["Message"]

    def test_unreadable_stack_member_is_blocked(self, repo, capsys):
        """The target answers, then the lookup of the member below it fails."""
        gh = _stack(repo, main_moves=False)
        gh.unreadable = f"/pulls/{_StackGitHub._BOTTOM}"
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (3, False)

    def test_behind_stack_without_a_baseline_edit_merges(self, repo, capsys):
        _git(repo, "checkout", "-q", "-b", "bottom")
        bottom = _commit(repo, "app.py", "x = 1\n")
        _git(repo, "checkout", "-q", "-b", "top")
        top = _commit(repo, "more.py", "y = 1\n")
        _git(repo, "checkout", "-q", "main")
        _commit(repo, "violation.py", "subprocess.run(x, encoding='utf-8')\n")
        gh = _StackGitHub(repo, bottom, top)
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (0, True)

    def test_fresh_stack_merges(self, repo, capsys):
        gh = _stack(repo, main_moves=False)
        code, _ = _run_merge(gh, capsys)
        assert (code, gh.merged) == (0, True)
