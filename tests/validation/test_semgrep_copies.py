"""The pre-push scan reads identical plugin copies once and still reports every path.

Coverage:

- positive: copies share one scan target, and each path gets its own finding, error, and
  scanned entry, also when the finding is in a later batch.
- negative: other bytes, another path below the root, and a path outside the plugin roots
  are scanned on their own, so no rule with a path filter misses a file.
- edge: unreadable files, invalid reports, and records without a path pass through.
- real CLI: the report built from one scan equals the report from scanning every copy.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.validation import git_hook_policy as policy
from scripts.validation import semgrep_copies
from scripts.validation.semgrep_constant_sql import RAW_SQL_RULE_ID
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from scripts.validation.semgrep_findings import JsonValue

    JsonObject = dict[str, JsonValue]

ROOTS = ("src/claude", "src/codex", "src/hermes/project-toolkit-delivery")
REPO_ROOT = Path(__file__).resolve().parents[2]
CURL_EVAL = "yaml.github-actions.security.curl-eval.curl-eval"
run_semgrep_tree = vars(policy)["_run_semgrep_tree"]
CompletedProcess = policy.subprocess.CompletedProcess


def _write(tree: Path, files: dict[str, str]) -> list[str]:
    for name, text in files.items():
        target = tree / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode("utf-8"))
    return list(files)


def _finding(path: str, severity: str = "ERROR", rule: str = "rule") -> JsonObject:
    return {
        "check_id": rule,
        "path": path,
        "start": {"line": 1},
        "end": {"line": 1},
        "extra": {"severity": severity, "fingerprint": f"hash of {path}"},
    }


def _fake_semgrep(
    monkeypatch: pytest.MonkeyPatch,
    findings: Callable[[str], list[JsonObject]],
    errors: Callable[[str], list[JsonObject]] = lambda _path: [],
) -> list[list[str]]:
    # Replace the Semgrep child with one that reports per target. Return its target lists.
    calls: list[list[str]] = []

    def run(command, *_args, **_kwargs):
        targets = list(command[list(command).index("--") + 1 :])
        calls.append(targets)
        results = [found for target in targets for found in findings(target)]
        report = {
            "results": results,
            "errors": [error for target in targets for error in errors(target)],
            "paths": {"scanned": targets},
        }
        return CompletedProcess(command, 1 if results else 0, json.dumps(report), "")

    monkeypatch.setattr(policy, "_resolve_semgrep_executable", lambda _root: "semgrep")
    monkeypatch.setattr(policy, "_run_command", run)
    return calls


def _absolute(tree: Path, paths: Sequence[str]) -> list[str]:
    return [str(tree / path) for path in paths]


def test_identical_copies_are_scanned_once_and_reported_on_each_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write(tmp_path, {f"{root}/skills/a/x.py": "bad\n" for root in ROOTS})
    calls = _fake_semgrep(monkeypatch, lambda path: [_finding(path)])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    report = json.loads(result.stdout)
    verify_equal(calls, [[str(tmp_path / paths[0])]])
    verify_equal(result.returncode, 1)
    verify_equal([found["path"] for found in report["results"]], _absolute(tmp_path, paths))
    verify_equal(report["paths"]["scanned"], _absolute(tmp_path, paths))
    verify("read 1 file(s) for 3 paths" in result.stderr)


def test_copy_carries_no_fingerprint_of_another_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write(tmp_path, {f"{root}/x.py": "bad\n" for root in ROOTS[:2]})
    _fake_semgrep(monkeypatch, lambda path: [_finding(path)])

    report = json.loads(run_semgrep_tree(tmp_path, paths, REPO_ROOT).stdout)

    scanned, copied = (found["extra"] for found in report["results"])
    verify_equal(scanned["fingerprint"], f"hash of {tmp_path / paths[0]}")
    verify_equal(copied, {"severity": "ERROR"})


@pytest.mark.parametrize(
    "files",
    [
        pytest.param(
            {"src/claude/x.py": "one\n", "src/codex/x.py": "two\n"},
            id="other-bytes",
        ),
        pytest.param(
            {"src/claude/a/x.py": "same\n", "src/codex/b/x.py": "same\n"},
            id="other-path-below-the-root",
        ),
        pytest.param(
            {"templates/x.py": "same\n", "scripts/x.py": "same\n"},
            id="outside-the-plugin-roots",
        ),
        pytest.param(
            {
                "src/claude/workflows/discussion.yaml": "same\n",
                "src/hermes/.github/workflows/discussion.yaml": "same\n",
            },
            id="hermes-folder-that-is-not-a-pack",
        ),
        pytest.param(
            {
                "src/claude/x.py": "same\n",
                "src/hermes/project-toolkit-invented/x.py": "same\n",
            },
            id="pack-that-is-not-on-the-list",
        ),
        pytest.param(
            {
                "src/claude/workflows/discussion.yaml": "same\n",
                "src/.github/workflows/discussion.yaml": "same\n",
            },
            id="src-folder-that-is-not-a-plugin",
        ),
    ],
)
def test_files_that_can_scan_differently_are_scanned_separately(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]
) -> None:
    paths = _write(tmp_path, files)
    last = str(tmp_path / paths[-1])
    calls = _fake_semgrep(monkeypatch, lambda path: [_finding(path)] if path == last else [])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(calls, [_absolute(tmp_path, paths)])
    verify(not result.stderr)
    verify_equal(result.returncode, 1)
    verify_equal([found["path"] for found in json.loads(result.stdout)["results"]], [last])


def test_blocking_finding_in_a_later_batch_names_each_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    count = policy.SEMGREP_BATCH_TARGET_LIMIT + 1
    files = {f"{root}/{i:03}.py": f"v = {i}\n" for i in range(count) for root in ROOTS[:2]}
    paths = _write(tmp_path, files)
    last = f"{count - 1:03}.py"
    calls = _fake_semgrep(monkeypatch, lambda path: [_finding(path)] if path.endswith(last) else [])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    half = policy.SEMGREP_BATCH_TARGET_LIMIT // 2
    verify_equal([len(targets) for targets in calls], [half, half, 1])
    verify_equal(result.returncode, 1)
    found_paths = [found["path"] for found in json.loads(result.stdout)["results"]]
    verify_equal(found_paths, _absolute(tmp_path, paths[-2:]))


@pytest.mark.parametrize(
    ("severities", "expected"),
    [(("ERROR", "ERROR"), 1), (("WARNING", "ERROR"), 1), (("WARNING", "INFO"), 0)],
)
def test_findings_in_every_batch_are_reported(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    severities: tuple[str, str],
    expected: int,
) -> None:
    """A copy's finding sits in its first batch, so one batch's report could miss it."""
    files = {f"{root}/a.py": "v = 1\n" for root in ROOTS[:2]}
    paths = _write(tmp_path, files | {"src/codex/b.py": "b\n", "src/codex/c.py": "c\n"})
    flagged = dict(zip(_absolute(tmp_path, paths[2:]), severities, strict=True))
    monkeypatch.setattr(policy, "SEMGREP_BATCH_TARGET_LIMIT", 2)
    calls = _fake_semgrep(
        monkeypatch, lambda path: [_finding(path, flagged[path])] if path in flagged else []
    )

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    report = json.loads(result.stdout)
    verify_equal([len(targets) for targets in calls], [1, 2])
    verify_equal(result.returncode, expected)
    verify_equal([found["path"] for found in report["results"]], list(flagged))
    verify_equal(report["paths"]["scanned"], _absolute(tmp_path, paths))


@pytest.mark.parametrize(
    ("failed_stdout", "failed_code", "expected"),
    [
        pytest.param("engine died", 7, 7, id="semgrep-exit"),
        pytest.param("not json", 0, 2, id="target-check"),
    ],
)
def test_failed_batch_keeps_the_findings_of_finished_batches(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_stdout: str,
    failed_code: int,
    expected: int,
) -> None:
    """A copy's finding can sit in an earlier batch than the failure beside that copy."""
    paths = _write(tmp_path, {"src/codex/a.py": "a\n", "src/codex/b.py": "b\n"})
    found = str(tmp_path / paths[0])
    report = {"results": [_finding(found)], "errors": [], "paths": {"scanned": [found]}}
    outputs = iter(
        [
            CompletedProcess([], 1, json.dumps(report), "first note\n"),
            CompletedProcess([], failed_code, failed_stdout, "second note\n"),
        ]
    )
    monkeypatch.setattr(policy, "SEMGREP_BATCH_TARGET_LIMIT", 1)
    monkeypatch.setattr(policy, "_resolve_semgrep_executable", lambda _root: "semgrep")
    monkeypatch.setattr(policy, "_run_command", lambda *_a, **_k: next(outputs))

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(result.returncode, expected)
    verify_equal(result.stdout.splitlines(), [json.dumps(report), failed_stdout])
    verify(result.stderr.startswith("first note\nsecond note\n"))


def test_scan_error_still_reports_the_finding_beside_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Batches fill up before the copies leave, so `b.py` and `c.py` stay together."""
    files = {f"{root}/a.py": "a\n" for root in ROOTS[:2]}
    paths = _write(tmp_path, files | {"src/codex/b.py": "b\n", "src/codex/c.py": "c\n"})
    broken, flagged = _absolute(tmp_path, paths[2:])
    monkeypatch.setattr(policy, "SEMGREP_BATCH_TARGET_LIMIT", 2)
    _fake_semgrep(
        monkeypatch,
        lambda path: [_finding(path)] if path == flagged else [],
        lambda path: [{"path": path, "message": "engine error"}] if path == broken else [],
    )

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(result.returncode, 2)
    report = json.loads(result.stdout.splitlines()[-1])
    verify_equal([found["path"] for found in report["results"]], [flagged])


def test_batch_of_copies_only_starts_no_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write(tmp_path, {f"{root}/x.py": "v = 1\n" for root in ROOTS})
    monkeypatch.setattr(policy, "SEMGREP_BATCH_TARGET_LIMIT", 1)
    calls = _fake_semgrep(monkeypatch, lambda _path: [])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(calls, [[str(tmp_path / paths[0])]])
    verify_equal(json.loads(result.stdout)["paths"]["scanned"], _absolute(tmp_path, paths))


def test_spent_budget_counts_each_unscanned_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write(tmp_path, {f"{root}/x.py": "v = 1\n" for root in ROOTS})
    calls = _fake_semgrep(monkeypatch, lambda _path: [])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT, deadline=0.0)

    verify_equal(calls, [])
    verify_equal(result.returncode, 1)
    verify(f"before scanning {len(ROOTS)} remaining target(s)" in result.stderr)


def test_omitted_representative_blocks_and_names_each_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _write(tmp_path, {f"{root}/x.py": "v = 1\n" for root in ROOTS})
    monkeypatch.setattr(policy, "_resolve_semgrep_executable", lambda _root: "semgrep")
    empty = json.dumps({"results": [], "errors": [], "paths": {"scanned": []}})
    monkeypatch.setattr(
        policy, "_run_command", lambda *_a, **_k: CompletedProcess([], 0, empty, "")
    )

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(result.returncode, 2)
    for path in paths:
        verify(str(tmp_path / path) in result.stderr)


def test_constant_sql_is_cleared_and_noted_for_each_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    source = 'c.execute("select " + "1")\n'
    paths = _write(tmp_path, {f"{root}/x.py": source for root in ROOTS})
    _fake_semgrep(monkeypatch, lambda path: [_finding(path, rule=RAW_SQL_RULE_ID)])

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(result.returncode, 0)
    notes = capsys.readouterr().err
    for path in paths:
        verify(f"{tmp_path / path}:1: cleared" in notes)


@pytest.mark.parametrize(("body", "expected"), [("if ($x) { 'a' }", 0), ("echo a", 2)])
def test_parse_error_is_judged_on_each_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, expected: int
) -> None:
    """A tolerated PowerShell error stays tolerated, and any other error still blocks."""
    shell = "pwsh" if expected == 0 else "bash"
    workflow = f"steps:\n  - shell: {shell}\n    run: |\n      {body}\n"
    paths = _write(tmp_path, {f"{root}/action.yml": workflow for root in ROOTS})
    start = workflow.index(body)
    span = {
        "start": {"line": 4, "col": 7, "offset": start},
        "end": {"line": 4, "col": 7 + len(body), "offset": start + len(body)},
    }

    def error(path: str) -> list[JsonObject]:
        return [
            {
                "code": 3,
                "level": "warn",
                "type": ["PartialParsing", [{"path": path, **span}]],
                "message": f"Syntax error at line {path}:4: When parsing a snippet as Bash "
                f"for metavariable-pattern in rule '{CURL_EVAL}', `x` was unexpected",
                "path": path,
                "spans": [{"file": path, **span}],
            }
        ]

    _fake_semgrep(monkeypatch, lambda _path: [], error)

    result = run_semgrep_tree(tmp_path, paths, REPO_ROOT)

    verify_equal(result.returncode, expected)
    expected_errors = [found for path in _absolute(tmp_path, paths) for found in error(path)]
    verify_equal(json.loads(result.stdout)["errors"], expected_errors)


def test_unreadable_file_is_scanned_on_its_own(tmp_path: Path) -> None:
    paths = ["src/claude/gone.py", "src/codex/gone.py"]

    groups = semgrep_copies.group_copies(tmp_path, paths)

    verify_equal(groups, {target: [target] for target in _absolute(tmp_path, paths)})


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


def test_report_without_copies_is_not_rewritten() -> None:
    stdout = '{ "results": [],  "errors": [] }'

    verify_equal(semgrep_copies.expand_report(stdout, {"/t/a": ["/t/a"]}), stdout)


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

    verify(len(names) >= len(ROOTS))
    for name in names:
        verify_equal(semgrep_copies.PLUGIN_ROOT_RE.sub("", f"{name}/x.py"), "x.py")


@pytest.mark.parametrize(
    ("start_folder", "folder_rule_findings"),
    [
        pytest.param(REPO_ROOT, 0, id="start-in-repository"),
        pytest.param(Path("tree"), 2, id="start-in-scan-tree"),
    ],
)
def test_real_cli_report_equals_a_scan_of_every_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, start_folder: Path, folder_rule_findings: int
) -> None:
    """Semgrep itself is the oracle: scan every copy, then scan once and expand.

    The hook starts Semgrep in the repository, outside the scan tree. A rule's path filter
    then sees only the file name. From inside the tree it sees each folder, so that case
    fails if a file under `src/hermes/.github/` ever shares a plugin file's scan.
    """
    try:
        vars(policy)["_resolve_semgrep_executable"]()
    except (FileNotFoundError, RuntimeError) as error:
        pytest.skip(f"semgrep executable is unavailable: {error}")
    config = tmp_path / "rules.yml"
    config.write_text(
        "rules:\n"
        "  - id: any-call\n    languages: [python]\n    severity: ERROR\n"
        "    message: call of $F\n    pattern: $F(...)\n"
        "  - id: only-in-one-folder\n    languages: [python]\n    severity: ERROR\n"
        "    message: filtered\n    pattern: $F(...)\n"
        "    paths:\n      include: ['**/.github/scripts/*.py']\n",
        encoding="utf-8",
    )
    tree = tmp_path / "tree"
    calls = "f(1)\ng('\u00e9')\n"
    files = {f"{root}/scripts/a.py": calls for root in ROOTS}
    files |= {f"{root}/broken.py": "def f(:\n  x = = 3\n" for root in ROOTS}
    files |= {"src/hermes/.github/scripts/a.py": calls, "src/codex/one.py": "h()\n"}
    paths = _write(tree, files)
    build = vars(policy)["_semgrep_command"]
    monkeypatch.setattr(
        policy, "_semgrep_command", lambda _config, batch, _root: build(str(config), batch)
    )
    monkeypatch.setattr(policy, "_verify_semgrep_targets", lambda result, *_a: result)

    def scan():
        report = json.loads(run_semgrep_tree(tree, paths, tmp_path / start_folder).stdout)
        for found in report["results"]:
            found["extra"].pop("fingerprint", None)
        return report

    once = scan()
    monkeypatch.setattr(
        semgrep_copies,
        "group_copies",
        lambda root, names: {str(root / name): [str(root / name)] for name in names},
    )
    each = scan()

    def as_set(records):
        return sorted(json.dumps(record, sort_keys=True) for record in records)

    rules = [found["check_id"].rpartition(".")[2] for found in each["results"]]
    verify_equal(rules.count("any-call"), 2 * (len(ROOTS) + 1) + 1)
    verify_equal(rules.count("only-in-one-folder"), folder_rule_findings)
    verify(each["errors"])
    verify_equal(as_set(once["results"]), as_set(each["results"]))
    verify_equal(as_set(once["errors"]), as_set(each["errors"]))
    verify_equal(sorted(once["paths"]["scanned"]), sorted(each["paths"]["scanned"]))
