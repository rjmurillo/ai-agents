"""Unit tests for baseline_freshness.py (issue #7896)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.github_core import baseline_freshness as _mod
from tests.lib.expectations import expect, expect_equal
from tests.skills.claude_skills_import import import_skill_script

_SCRIPTS = ".claude/skills/github/scripts/pr"
_ready = import_skill_script(f"{_SCRIPTS}/test_pr_merge_ready.py", "merge_ready_freshness")
_auto = import_skill_script(f"{_SCRIPTS}/set_pr_auto_merge.py", "set_pr_auto_merge_freshness")
_evaluate = vars(_ready)["_evaluate_baseline"]
_refuse = vars(_auto)["_refuse_baseline_edit"]

_HEAD = "a" * 40
_PULL = {"changed_files": 1, "base": {"ref": "release/1.x"}}


class _Api:
    """Answer gh_api_get by endpoint kind and record what was asked."""

    def __init__(self, *, errors=(), **answers):
        self.answers = {"pull": _PULL, "compare": {"behind_by": 1}, "pages": [[]], **answers}
        self.errors = dict(errors)
        self.calls: list[str] = []

    def __call__(self, endpoint: str):
        self.calls.append(endpoint)
        kind = "compare" if "/compare/" in endpoint else "files" if "/files" in endpoint else "pull"
        answer = self._page(endpoint) if kind == "files" else self.answers[kind]
        error = self.errors.get(kind, "")
        return ("" if error else answer), error

    def _page(self, endpoint: str):
        index = int(endpoint.rsplit("page=", 1)[1]) - 1
        return next(iter(self.answers["pages"][index:]), [])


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
        "scripts/skill_description_budget.json",
        "scripts/agent_description_budget.json",
    ],
)
def test_baseline_file_names(path: str) -> None:
    reason = _ask(_Api(pages=[[{"filename": path}]]))
    expect(path in reason, reason)


@pytest.mark.parametrize(
    "path",
    [
        "tests/strict_baseline_helpers.py",
        "docs/baseline.md",
        "scripts/rebaseline.txt",
        "scripts/ci/baseline.txt.bak",
        "baseline/readme.txt",
        ".github/workflows/passive-context-budget.yml",
        "docs/budget.md",
    ],
)
def test_other_file_names(path: str) -> None:
    expect_equal(_ask(_Api(pages=[[{"filename": path}]])), "")


def test_current_head_needs_no_file_list() -> None:
    api = _Api(compare={"behind_by": 0})
    expect_equal(_ask(api), "")
    expect_equal([call for call in api.calls if "/files" in call], [])


def test_compare_uses_the_pull_request_base_and_the_pinned_head() -> None:
    api = _Api(compare={"behind_by": 0})
    _ask(api)
    expect(f"repos/o/r/compare/release/1.x...{_HEAD}" in api.calls, str(api.calls))


def test_baseline_on_the_second_page_is_found() -> None:
    first = [{"filename": f"f{i}.py"} for i in range(100)]
    api = _Api(
        pull={**_PULL, "changed_files": 101}, pages=[first, [{"filename": "x_baseline.txt"}]]
    )
    reason = _ask(api)
    expect("x_baseline.txt" in reason, reason)


def test_long_baseline_list_is_shortened() -> None:
    names = [{"filename": f"{c}_baseline.txt"} for c in "abcde"]
    reason = _ask(_Api(pull={**_PULL, "changed_files": 5}, pages=[names]))
    expect("and 2 more" in reason, reason)
    expect("d_baseline" not in reason, reason)


@pytest.mark.parametrize(
    "api",
    [
        _Api(errors={"pull": "HTTP 502"}),
        _Api(errors={"compare": "HTTP 502"}),
        _Api(errors={"files": "HTTP 502"}),
        _Api(pull=[]),
        _Api(pull={"changed_files": 1, "base": {}}),
        _Api(pull={"changed_files": 1, "base": "main"}),
        _Api(pull={"changed_files": 1, "base": {"ref": 7}}),
        _Api(pull={"base": {"ref": "main"}}),
        _Api(compare={"status": "diverged"}),
        _Api(compare=[]),
        _Api(pages=[{"message": "nope"}]),
        _Api(pages=[["not a dict"]]),
        _Api(pages=[[{"status": "modified"}]]),
        _Api(pages=[[{"filename": 7}]]),
        _Api(pages=[[{"filename": "a.py", "previous_filename": 7}]]),
        _Api(compare={"behind_by": False}),
    ],
    ids=[
        "pull-502",
        "compare-502",
        "files-502",
        "pull-not-an-object",
        "pull-without-base-ref",
        "base-not-an-object",
        "base-ref-not-text",
        "pull-without-file-count",
        "compare-without-behind-by",
        "compare-not-an-object",
        "files-not-a-list",
        "file-entry-not-an-object",
        "file-entry-without-a-name",
        "file-name-not-text",
        "old-file-name-not-text",
        "behind-by-is-a-bool",
    ],
)
def test_unreadable_answer_raises(api: _Api) -> None:
    with pytest.raises(_mod.BaselineLookupError):
        _ask(api)


# Run the readiness CLI with only the baseline lookup varied.
def _run_readiness(capsys, evaluate, reasons=(), *, ruleset_failed=False) -> tuple[int, dict]:
    pull = {
        "state": "OPEN",
        "mergeable": "MERGEABLE",
        "mergeStateStatus": "CLEAN",
        "headRefOid": _HEAD,
        "baseRefName": "main",
        "baseRepository": {"defaultBranchRef": {"name": "main"}},
    }
    checks: tuple = ([], [], [], [], [], True, [], True, ruleset_failed)

    def threads(_pr, _ignore, out, *_args):
        out.extend(reasons)
        return 0, 0, True, []

    with (
        patch.object(_ready, "assert_gh_authenticated"),
        patch.object(_ready, "_fetch_pr_data", return_value=pull),
        patch.object(_ready, "_evaluate_review_threads", side_effect=threads),
        patch.object(_ready, "_evaluate_ci_checks", return_value=checks),
        patch.object(_ready, "_load_advisory_agent_workflows", return_value=frozenset()),
        patch.object(_ready, "stale_baseline_reason", side_effect=[evaluate]),
    ):
        code = _ready.main(["--owner", "o", "--repo", "r", "--pull-request", "7"])
    return code, json.loads(capsys.readouterr().out)


_unreadable = _ready.BaselineLookupError("repos/o/r", "HTTP 502")


def test_readiness_exits_3_when_only_the_lookup_failed(capsys) -> None:
    code, result = _run_readiness(capsys, _unreadable)
    expect_equal((code, result["BaselineLookupFailed"], result["CanMerge"]), (3, True, False))


def test_readiness_exits_1_when_another_reason_blocks(capsys) -> None:
    code, result = _run_readiness(capsys, _unreadable, reasons=["1 unresolved thread"])
    expect_equal((code, result["BaselineLookupFailed"]), (1, True))


def test_readiness_exits_1_for_a_stale_baseline(capsys) -> None:
    code, result = _run_readiness(capsys, "stale")
    expect_equal((code, result["StaleBaseline"], result["Tier"]), (1, True, "BEHIND"))


def test_readiness_exits_3_when_both_lookups_failed(capsys) -> None:
    code, _ = _run_readiness(
        capsys, _unreadable, reasons=["ruleset lookup failed"], ruleset_failed=True
    )
    expect_equal(code, 3)


def test_readiness_skips_the_lookup_for_a_pr_that_is_not_open() -> None:
    reasons: list[str] = []
    with patch.object(_ready, "stale_baseline_reason") as lookup:
        expect_equal(_evaluate("MERGED", _HEAD, ("o/r", 7), reasons), "skipped")
    lookup.assert_not_called()
    expect_equal(reasons, [])


def test_readiness_blocks_an_unknown_head() -> None:
    reasons: list[str] = []
    expect_equal(_evaluate("OPEN", "", ("o/r", 7), reasons), "unknown")
    expect("o/r#7: the PR head SHA is unknown" in reasons[0], reasons[0])


def test_enable_auto_merge_exits_3_when_the_lookup_fails() -> None:
    error = _auto.BaselineLookupError("repos/o/r", "HTTP 502")
    with (
        patch.object(_auto, "auto_merge_baseline_reason", side_effect=error),
        pytest.raises(SystemExit) as caught,
    ):
        _refuse("o/r", 7, "SQUASH")
    expect_equal(caught.value.code, 3)


def test_enable_auto_merge_refusal_prints_the_direct_merge_command(capsys) -> None:
    with (
        patch.object(_auto, "auto_merge_baseline_reason", return_value="PR #7 edits it"),
        pytest.raises(SystemExit) as caught,
    ):
        _refuse("o/r", 7, "SQUASH")
    expect_equal(caught.value.code, 3)
    error = capsys.readouterr().err
    command = "merge_pr.py --owner o --repo r --pull-request 7 --strategy squash"
    expect(command in error, error)
    expect("--expected-head-sha" in error, error)


def test_disable_auto_merge_never_needs_the_lookup() -> None:
    pull = {"id": "PR_x", "number": 7, "state": "OPEN", "autoMergeRequest": None}
    with (
        patch.object(_auto, "assert_gh_authenticated"),
        patch.object(_auto, "get_pr_node_id", return_value=("PR_x", pull)),
        patch.object(_auto, "auto_merge_baseline_reason") as lookup,
    ):
        code = _auto.main(["--owner", "o", "--repo", "r", "--pull-request", "7", "--disable"])
    expect_equal(code, 0)
    lookup.assert_not_called()


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
def test_enable_auto_merge_skips_the_lookup_for_a_pr_that_is_not_open(state: str) -> None:
    with (
        patch.object(_auto, "assert_gh_authenticated"),
        patch.object(_auto, "get_pr_node_id", return_value=("PR_x", {"state": state})),
        patch.object(_auto, "auto_merge_baseline_reason") as lookup,
        pytest.raises(SystemExit),
    ):
        _auto.main(["--owner", "o", "--repo", "r", "--pull-request", "7", "--enable", "--dry-run"])
    lookup.assert_not_called()


@pytest.mark.parametrize("control", ["\n", "\x1b[2K\x1b[1G", "\u202e", "\x07"])
def test_a_file_name_cannot_forge_a_line_of_output(control: str) -> None:
    name = f"x{control}PR #7 is READY to merge{control}_baseline.txt"
    reason = _ask(_Api(pages=[[{"filename": name}]]))
    expect("READY" in reason, reason)
    expect(reason.isprintable(), repr(reason))


def test_a_base_branch_name_cannot_reorder_the_output() -> None:
    api = _Api(
        pull={"changed_files": 1, "base": {"ref": "rel\u202eease"}},
        pages=[[{"filename": "x_baseline.txt"}]],
    )
    with patch.object(_mod, "gh_api_get", side_effect=api):
        reasons = [_ask(api), _mod.auto_merge_baseline_reason("o/r", 7)]
    for reason in reasons:
        expect("rel ease" in reason, repr(reason))
        expect(reason.isprintable(), repr(reason))


_FAILED = {"FailedRequiredChecks": ["test"]}
_THREAD = {"UnresolvedThreads": 1}


@pytest.mark.parametrize(
    ("result", "tier"),
    [
        ({"MergeStateStatus": "CLEAN"}, "BEHIND"),
        ({"MergeStateStatus": "CLEAN", **_THREAD}, "BEHIND"),
        ({"MergeStateStatus": "UNSTABLE", **_FAILED}, "BEHIND"),
        ({"MergeStateStatus": "BLOCKED", **_FAILED}, "BEHIND"),
        ({"MergeStateStatus": "BLOCKED"}, "BLOCKED"),
        ({"MergeStateStatus": "DIRTY"}, "DIRTY"),
        ({"MergeStateStatus": "UNKNOWN"}, "UNSUPPORTED"),
        ({"MergeStateStatus": "CLEAN", "IsDraft": True}, "SKIP"),
    ],
)
@pytest.mark.parametrize("is_bot", [False, True])
def test_stale_baseline_outranks_the_work_tiers_only(result, tier, is_bot) -> None:
    stale = {"State": "OPEN", "StaleBaseline": True, **result}
    expect_equal(_ready.classify_tier(stale, is_bot=is_bot), tier)


def test_every_ratchet_data_file_of_this_repository_is_matched() -> None:
    root = Path(__file__).resolve().parents[1] / "scripts"
    data = [path for path in root.rglob("*") if path.suffix in {".txt", ".json"}]
    named = [path.name for path in data if {"baseline", "budget"} & set(path.stem.split("_"))]
    expect(len(named) > 1, "found no ratchet data files")
    expect_equal([name for name in named if not _ask(_Api(pages=[[{"filename": name}]]))], [])
