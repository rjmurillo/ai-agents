"""Unit tests for grouping identical plugin copies and expanding their reports.

Coverage:

- positive: each record moves to every copy, and joined reports keep every record.
- negative: a malformed report stays unchanged, so the target check blocks the push.
- edge: unreadable files, paths with JSON escapes, and records without a path.

`test_semgrep_copies_gate.py` covers the scan that uses this module.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.validation import git_hook_policy as policy
from scripts.validation import semgrep_copies
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
CompletedProcess = policy.subprocess.CompletedProcess


def test_unreadable_file_is_scanned_on_its_own(tmp_path: Path) -> None:
    paths = ["src/claude/gone.py", "src/codex/gone.py"]

    groups = semgrep_copies.group_copies(tmp_path, paths)

    verify_equal(groups, {str(tmp_path / path): [str(tmp_path / path)] for path in paths})


@pytest.mark.parametrize(
    "stdout",
    [
        "not json",
        "[]",
        '{"results": [], "errors": []}',
        '{"results": [], "errors": [], "paths": []}',
        '{"results": 1, "errors": [], "paths": {"scanned": ["/t/a"]}}',
        '{"results": [], "errors": ["text"], "paths": {"scanned": ["/t/a"]}}',
        '{"results": [], "errors": [], "paths": {"scanned": [["/t/a"]]}}',
        '{"results": [], "errors": {}, "paths": {"scanned": ["/t/a"]}}',
        '{"results": "", "errors": [], "paths": {"scanned": ["/t/a"]}}',
        '{"results": [], "errors": [], "paths": {"scanned": {"/t/a": 1}}}',
    ],
)
def test_malformed_report_is_left_for_the_target_check(stdout: str) -> None:
    """No copy is listed as scanned, so the target check blocks the push."""
    result = CompletedProcess([], 0, stdout, "")
    expanded = semgrep_copies.expand_result(result, {"/t/a": ["/t/a", "/t/b"]})

    verify_equal(expanded.stdout, stdout)
    verify_equal(expanded.stderr, "")


def test_record_without_a_scanned_path_is_kept_once() -> None:
    records = [{"message": "engine failed"}, {"path": "/t/other"}]
    stdout = json.dumps({"results": [], "errors": records, "paths": {"scanned": ["/t/a"]}})

    report = json.loads(semgrep_copies.expand_report(stdout, {"/t/a": ["/t/a", "/t/b"]}))

    verify_equal(report["errors"], records)
    verify_equal(report["paths"]["scanned"], ["/t/a", "/t/b"])


def test_path_with_json_escapes_is_moved_in_every_string() -> None:
    old, new = 'C:\\t\\"q" \u00e9.py', 'D:\\t\\"q" \u00e9.py'
    record = {"path": old, "extra": {"message": f"in {old}:1"}, "spans": [{"file": old}]}
    stdout = json.dumps({"results": [record], "errors": [], "paths": {"scanned": [old]}})

    report = json.loads(semgrep_copies.expand_report(stdout, {old: [old, new]}))

    moved = {"path": new, "extra": {"message": f"in {new}:1"}, "spans": [{"file": new}]}
    verify_equal(report["results"], [record, moved])


def test_join_keeps_findings_beside_a_report_without_results() -> None:
    bare = {"errors": [], "paths": {"scanned": ["/t/a"]}}
    found = {"results": [{"path": "/t/b"}], "errors": [], "paths": {"scanned": ["/t/b"]}}

    for order in ([bare, found], [found, bare]):
        joined = semgrep_copies.join_results(
            [CompletedProcess([], 0, json.dumps(one), "") for one in order]
        )

        verify_equal(json.loads(joined.stdout)["results"], found["results"])


def test_join_keeps_the_messages_of_every_batch() -> None:
    stdout = '{"results": [], "errors": [], "paths": {"scanned": []}}'

    joined = semgrep_copies.join_results(
        [CompletedProcess([], 0, stdout, f"{name}\n") for name in ("first", "second")]
    )

    verify_equal(joined.stderr, "first\nsecond\n")


def test_every_plugin_tree_in_this_repository_is_a_known_root() -> None:
    """A new plugin tree would scan every copy again until it joins the list."""
    trees = [path.parent for path in (REPO_ROOT / "src").glob("*/skills")]
    trees += [path.parent for path in (REPO_ROOT / "src/hermes").glob("*/skills")]
    names = [tree.relative_to(REPO_ROOT).as_posix() for tree in trees]

    verify({"src/claude", "src/hermes/project-toolkit-delivery"} <= set(names))
    for name in names:
        verify_equal(semgrep_copies.PLUGIN_ROOT_RE.sub("", f"{name}/x.py"), "x.py")
