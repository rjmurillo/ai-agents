"""Unit tests for the baseline guard in auto_merge_guard.py (issue #7896)."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from tests.skills.claude_skills_import import import_cached_module, import_skill_script

_SCRIPTS = ".claude/skills/github/scripts/pr"
_mod = import_cached_module(f"{_SCRIPTS}/auto_merge_guard.py", "auto_merge_guard")
_ready = import_skill_script(f"{_SCRIPTS}/test_pr_merge_ready.py", "merge_ready_freshness")
_auto = import_skill_script(f"{_SCRIPTS}/set_pr_auto_merge.py", "set_pr_auto_merge_freshness")

_HEAD = "a" * 40
_PULL = {"changed_files": 1, "base": {"ref": "release/1.x"}}


class _Api:
    """Answer gh_api_get by endpoint kind and record what was asked."""

    def __init__(self, *, pull=_PULL, compare=None, pages=None, errors=()):
        self.pull = pull
        self.compare = {"behind_by": 1} if compare is None else compare
        self.pages = pages if pages is not None else [[]]
        self.errors = dict(errors)
        self.calls: list[str] = []

    def __call__(self, endpoint: str):
        self.calls.append(endpoint)
        kind = "compare" if "/compare/" in endpoint else "files" if "/files" in endpoint else "pull"
        if kind in self.errors:
            return None, self.errors[kind]
        if kind == "files":
            page = int(endpoint.rsplit("page=", 1)[1])
            return (self.pages[page - 1] if page <= len(self.pages) else []), ""
        return getattr(self, kind), ""


def _ask(api: _Api):
    with patch.object(_mod, "gh_api_get", side_effect=api):
        return _mod.stale_baseline_reason("o/r", 7, _HEAD)


@pytest.mark.parametrize(
    "path",
    [
        "scripts/ci/subprocess_encoding_count_baseline.txt",
        "scripts/validation/skill_md_portability_baseline.json",
        ".jscpd-baseline.json",
        "baseline.yml",
        "ci/lint.baseline.yaml",
        "ci/LINT_BASELINE.JSON",
    ],
)
def test_baseline_file_names(path: str) -> None:
    reason = _ask(_Api(pages=[[{"filename": path}]]))
    assert reason is not None and path in reason


@pytest.mark.parametrize(
    "path",
    [
        "tests/strict_baseline_helpers.py",
        "docs/baseline.md",
        "scripts/rebaseline.txt",
        "scripts/ci/baseline.txt.bak",
        "baseline/readme.txt",
    ],
)
def test_other_file_names(path: str) -> None:
    assert _ask(_Api(pages=[[{"filename": path}]])) is None


def test_current_head_needs_no_file_list() -> None:
    api = _Api(compare={"behind_by": 0})
    assert _ask(api) is None
    assert not [call for call in api.calls if "/files" in call]


def test_compare_uses_the_pull_request_base_and_the_pinned_head() -> None:
    api = _Api(compare={"behind_by": 0})
    _ask(api)
    assert f"repos/o/r/compare/release/1.x...{_HEAD}" in api.calls


def test_baseline_on_the_second_page_is_found() -> None:
    first = [{"filename": f"f{i}.py"} for i in range(100)]
    api = _Api(
        pull={**_PULL, "changed_files": 101}, pages=[first, [{"filename": "x_baseline.txt"}]]
    )
    reason = _ask(api)
    assert reason is not None and "x_baseline.txt" in reason


def test_long_baseline_list_is_shortened() -> None:
    names = [{"filename": f"{c}_baseline.txt"} for c in "abcde"]
    reason = _ask(_Api(pull={**_PULL, "changed_files": 5}, pages=[names]))
    assert reason is not None and "and 2 more" in reason and "d_baseline" not in reason


@pytest.mark.parametrize(
    "api",
    [
        _Api(errors={"pull": "HTTP 502"}),
        _Api(errors={"compare": "HTTP 502"}),
        _Api(errors={"files": "HTTP 502"}),
        _Api(pull=[]),
        _Api(pull={"changed_files": 1, "base": {}}),
        _Api(pull={"base": {"ref": "main"}}),
        _Api(compare={"status": "diverged"}),
        _Api(compare=[]),
        _Api(pages=[{"message": "nope"}]),
        _Api(pages=[["not a dict"]]),
        _Api(pages=[[{"status": "modified"}]]),
        _Api(compare={"behind_by": False}),
    ],
    ids=lambda api: f"{sorted(api.errors)}-{api.pull}-{api.compare}-{api.pages}"[:60],
)
def test_unreadable_answer_raises(api: _Api) -> None:
    with pytest.raises(_mod.BaselineLookupError):
        _ask(api)


def _run_readiness(capsys, evaluate, reasons=(), ruleset_failed=False) -> tuple[int, dict]:
    """Run the readiness CLI with only the baseline lookup varied."""
    pull = {
        "state": "OPEN",
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "headRefOid": _HEAD,
        "baseRefName": "main",
        "baseRepository": {"defaultBranchRef": {"name": "main"}},
    }
    checks: tuple[object, ...] = ([], [], [], [], [], True, [], True, ruleset_failed)

    def threads(_pr, _ignore, out, *_args):
        out.extend(reasons)
        return 0, 0, True

    with (
        patch.object(_ready, "assert_gh_authenticated"),
        patch.object(_ready, "_fetch_pr_data", return_value=pull),
        patch.object(_ready, "_evaluate_review_threads", side_effect=threads),
        patch.object(_ready, "_evaluate_ci_checks", return_value=checks),
        patch.object(_ready, "_load_advisory_agent_workflows", return_value=frozenset()),
        patch.object(_ready, "stale_baseline_reason", side_effect=evaluate),
    ):
        code = _ready.main(["--owner", "o", "--repo", "r", "--pull-request", "7"])
    return code, json.loads(capsys.readouterr().out)


def _unreadable(*_args):
    raise _ready.BaselineLookupError("HTTP 502")


def test_readiness_exits_3_when_only_the_lookup_failed(capsys) -> None:
    code, result = _run_readiness(capsys, _unreadable)
    assert (code, result["BaselineLookupFailed"], result["CanMerge"]) == (3, True, False)


def test_readiness_exits_1_when_another_reason_blocks(capsys) -> None:
    code, result = _run_readiness(capsys, _unreadable, reasons=["1 unresolved thread"])
    assert (code, result["BaselineLookupFailed"]) == (1, True)


def test_readiness_exits_1_for_a_stale_baseline(capsys) -> None:
    code, result = _run_readiness(capsys, lambda *_args: "stale")
    assert (code, result["StaleBaseline"], result["Tier"]) == (1, True, "BEHIND")


def test_readiness_exits_3_when_both_lookups_failed(capsys) -> None:
    code, _ = _run_readiness(
        capsys, _unreadable, reasons=["ruleset lookup failed"], ruleset_failed=True
    )
    assert code == 3


def test_readiness_skips_the_lookup_for_a_pr_that_is_not_open() -> None:
    reasons: list[str] = []
    with patch.object(_ready, "stale_baseline_reason") as lookup:
        assert _ready._evaluate_baseline({"state": "MERGED"}, "o/r", 7, reasons) == (False, False)
    lookup.assert_not_called()
    assert reasons == []


def test_readiness_blocks_an_unknown_head() -> None:
    reasons: list[str] = []
    assert _ready._evaluate_baseline({"state": "OPEN"}, "o/r", 7, reasons) == (False, True)
    assert "head SHA is unknown" in reasons[0]


def test_enable_auto_merge_exits_3_when_the_lookup_fails() -> None:
    error = _auto.BaselineLookupError("HTTP 502")
    with (
        patch.object(_auto, "auto_merge_baseline_reason", side_effect=error),
        pytest.raises(SystemExit) as caught,
    ):
        _auto._refuse_baseline_edit("o/r", 7, "SQUASH")
    assert caught.value.code == 3


def test_enable_auto_merge_refusal_prints_the_direct_merge_command(capsys) -> None:
    with (
        patch.object(_auto, "auto_merge_baseline_reason", return_value="PR #7 edits it"),
        pytest.raises(SystemExit) as caught,
    ):
        _auto._refuse_baseline_edit("o/r", 7, "SQUASH")
    assert caught.value.code == 3
    assert "merge_pr.py --pull-request 7 --strategy squash" in capsys.readouterr().err


def test_disable_auto_merge_never_needs_the_lookup() -> None:
    pull = {"id": "PR_x", "number": 7, "state": "OPEN", "autoMergeRequest": None}
    with (
        patch.object(_auto, "assert_gh_authenticated"),
        patch.object(_auto, "get_pr_node_id", return_value=("PR_x", pull)),
        patch.object(_auto, "auto_merge_baseline_reason") as lookup,
    ):
        code = _auto.main(["--owner", "o", "--repo", "r", "--pull-request", "7", "--disable"])
    assert code == 0
    lookup.assert_not_called()
