"""The ruling check lets a head merge only on a ruling that counts."""

from __future__ import annotations

import ast
import json
import posixpath
import re
from pathlib import PurePosixPath
from typing import TYPE_CHECKING

import pytest

from scripts.factory import factory_ruling
from scripts.recheck.tools import LoginError, OutsideError, git
from tests.factory.factory_helpers import check_contains, check_equal, check_in

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.recheck.rows import Json

ROOT = factory_ruling.ROOT
PROGRAMS = {
    "factory_ruling",
    "post_issue_comment",
    "test_pr_merge_ready",
    "validate_review_marker",
}
HEAD, OTHER = "a" * 40, "b" * 40
THREADS = "Judge thread: mcp:judge\nRequester thread: mcp:worker"
MERGE = f"Factory ruling: MERGE {HEAD}\n{THREADS}"
HOLD = f"Factory ruling: HOLD {HEAD}\n{THREADS}"
REPLACED = f"{MERGE}\nReplaces: 1 because a red check changed: run 7 is green"


def _row(number: int, body: str | None, association: str = "OWNER", edited: str = "1") -> Json:
    return {
        "id": number,
        "body": body,
        "author_association": association,
        "created_at": "1",
        "updated_at": edited,
    }


class _GitHub:
    """Answers the three reads of the check."""

    def __init__(self) -> None:
        self.rows: list[Json] = []
        self.files: list[Json] = [["docs/a.md", None]]
        self.pull: dict[str, Json] = {"state": "open", "head": HEAD, "files": 1}

    def gh(self, *args: str) -> str:
        path = next(arg for arg in args if arg.startswith("repos/"))
        part = path.partition("?")[0].rpartition("/")[2]
        lists: dict[str, list[Json]] = {
            "comments": self.rows,
            "files": self.files,
            "5": [self.pull],
        }
        return "\n".join(json.dumps(row, ensure_ascii=False) for row in lists[part])


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> _GitHub:
    fake = _GitHub()
    monkeypatch.setattr(factory_ruling, "gh", fake.gh)
    return fake


@pytest.fixture
def run(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Give a call of the command with June's answers as Beads comments.

    Returns:
        The call.
    """

    def call(*june: str, head: str = HEAD) -> tuple[int, dict[str, Json]]:
        items = tmp_path / "items.json"
        comments = [
            {"id": f"c{at}", "text": text, "created_at": f"2027-01-01T00:00:0{at}Z"}
            for at, text in enumerate(june)
        ]
        items.write_text(json.dumps([{"id": "pilot-1", "comments": comments}]), encoding="utf-8")
        command = ["--pull-request", "5", "--head", head, "--beads-file", str(items)]
        code = factory_ruling.main(command)
        return code, json.loads(capsys.readouterr().out)

    return call


def test_a_merge_on_the_head_passes(github: _GitHub, run) -> None:
    github.rows = [_row(1, MERGE), _row(2, None), _row(3, "a normal comment")]
    code, answer = run()
    check_equal((code, answer["reasons"], answer["factory_merge"]), (0, [], [1]))


@pytest.mark.parametrize(
    "body",
    [
        MERGE.replace(HEAD, HEAD[:12]),
        MERGE.replace(HEAD, f"{HEAD} if the checks pass"),
        MERGE.replace("MERGE", "merge"),
        MERGE.replace("mcp:worker", "mcp:judge"),
        f"Factory ruling: MERGE {HEAD}",
    ],
    ids=["short-sha", "condition", "lower-case", "same-thread", "no-threads"],
)
def test_a_merge_in_another_form_is_ignored_and_listed(
    github: _GitHub,
    run,
    body: str,
) -> None:
    github.rows = [_row(4, body)]
    code, answer = run()
    check_equal((code, answer["ignored_comments"]), (1, [4]))


@pytest.mark.parametrize(
    "row",
    [
        _row(1, MERGE, association="NONE"),
        _row(1, MERGE, edited="2"),
        _row(1, MERGE.replace(HEAD, OTHER)),
        _row(1, f"I read this:\n\n{MERGE}"),
    ],
    ids=["stranger", "edited", "other-head", "quoted"],
)
def test_a_merge_that_does_not_count(github: _GitHub, run, row: Json) -> None:
    github.rows = [row]
    code, answer = run()
    check_equal((code, answer["reasons"]), (1, ["no MERGE names this head"]))


@pytest.mark.parametrize(
    "rows",
    [
        [_row(1, HOLD), _row(2, MERGE)],
        [_row(1, HOLD, edited="2"), _row(2, MERGE)],
        [_row(1, HOLD.replace(THREADS, "")), _row(2, MERGE)],
        [_row(1, HOLD), _row(2, MERGE + "\nReplaces: 1")],
        [_row(1, HOLD), _row(2, REPLACED.replace(HEAD, OTHER)), _row(3, MERGE)],
        [_row(1, HOLD), _row(2, REPLACED, edited="2"), _row(3, MERGE)],
    ],
    ids=["not-named", "edited-hold", "bare-hold", "no-fact", "named-elsewhere", "named-in-edit"],
)
def test_a_hold_stays_until_a_merge_on_this_head_names_it(
    github: _GitHub,
    run,
    rows: list[Json],
) -> None:
    github.rows = rows
    code, answer = run()
    check_equal((code, answer["reasons"]), (1, ["factory HOLD in force: [1]"]))


def test_a_later_merge_replaces_only_the_holds_that_it_names(
    github: _GitHub,
    run,
) -> None:
    github.rows = [_row(1, HOLD), _row(2, REPLACED)]
    check_equal(run()[0], 0)
    github.rows.append(_row(3, HOLD))
    code, answer = run()
    check_equal((code, answer["reasons"]), (1, ["factory HOLD in force: [3]"]))


def test_a_june_hold_on_the_head_always_wins(github: _GitHub, run) -> None:
    github.rows = [_row(1, MERGE)]
    hold, merge = f"June ruling: HOLD {HEAD}. Rebase first.", f"June ruling: MERGE {HEAD}"
    for said in ((hold, merge), (merge, hold), (f"**{hold}**", merge)):
        code, answer = run(*said)
        place = f"pilot-1/c{said.index(merge) ^ 1}"
        check_equal((code, answer["reasons"]), (1, [f"June HOLD in force: ['{place}']"]))


@pytest.mark.parametrize(
    "said",
    [
        "June ruling: HOLD aaaaaaa. wait",
        f"June ruling: HOLD. {OTHER} broke main",
        f"June ruling: HOLD on {HEAD}",
        "June ruling: HOLD. wait",
        "June ruling: __Hold__",
        "June ruling on PR 12: HOLD until the grade is green",
        "June's ruling: HOLD",
        f"June ruling: HOLD until {OTHER} is reverted",
        f"June ruling: HOLD. main is {OTHER}, and the head is {HEAD}",
        f"June ruling: **MERGE** {HEAD}, and hold the next one.",
    ],
)
def test_a_june_hold_without_a_head_holds_until_her_merge(github: _GitHub, run, said: str) -> None:
    github.rows = [_row(1, MERGE)]
    code, answer = run(said)
    check_equal((code, answer["reasons"]), (1, ["June HOLD in force: ['pilot-1/c0']"]))
    check_equal(answer["june_form"][factory_ruling.UNREAD], ["pilot-1/c0"])
    merge = f"June ruling: MERGE {HEAD}"
    check_equal(run(said, merge)[0], 0)
    code, answer = run(merge, said)
    check_equal((code, answer["reasons"]), (1, ["June HOLD in force: ['pilot-1/c1']"]))


@pytest.mark.parametrize("time", [None, "2027-01-01T00:00:05Z", "2027-01-01T00:00:04.5Z"])
def test_a_june_hold_without_a_head_stays_when_the_order_is_not_sure(time: str | None) -> None:
    hold = {"id": "h", "text": "June ruling: HOLD. wait", "created_at": time}
    merge = {"id": "m", "text": f"June ruling: MERGE {HEAD}", "created_at": "2027-01-01T00:00:05Z"}
    for comments in ([hold, merge], [merge, hold]):
        found = factory_ruling.read_june(json.dumps([{"id": "p", "comments": comments}]), HEAD)
        check_equal(found["HOLD"], ["p/h"])


def test_a_hold_with_a_sha_in_upper_case_holds(github: _GitHub, run) -> None:
    github.rows = [_row(1, MERGE)]
    check_equal(run(f"June ruling: HOLD {HEAD.upper()}")[0], 1)
    github.rows.append(_row(2, HOLD.replace(HEAD, HEAD.upper())))
    check_equal(run()[1]["reasons"], ["factory HOLD in force: [2]"])


def test_a_june_comment_that_is_no_hold_here(github: _GitHub, run) -> None:
    github.rows = [_row(1, MERGE)]
    code, answer = run(
        f"**June ruling: HOLD {OTHER}**",
        f"June ruling: HOLD {OTHER}",
        f"I asked June to hold {HEAD}.",
        f"June ruling: **MERGE** {HEAD}",
    )
    shown = {"MERGE": [], "HOLD": [], factory_ruling.UNREAD: ["pilot-1/c3"]}
    check_equal((code, answer["june_form"]), (0, shown))


def test_a_june_merge_is_enough_and_a_factory_hold_still_wins(
    github: _GitHub,
    run,
) -> None:
    june = f"June ruling: MERGE {HEAD}. Merge is once checks pass."
    check_equal(run(june)[0], 0)
    check_equal(run(june.replace(HEAD, OTHER))[0], 1)
    github.rows = [_row(1, HOLD)]
    check_equal(run(june)[0], 1)


@pytest.mark.parametrize("path", factory_ruling.JUDGE_PATHS)
def test_only_june_rules_on_a_change_to_the_judge(
    github: _GitHub,
    run,
    path: str,
) -> None:
    github.rows = [_row(1, MERGE)]
    github.files = [["docs/new.md", path]]
    code, answer = run()
    check_equal(code, 1)
    check_contains(str(answer["reasons"]), "only June rules on a change to the judge", path)
    check_equal(run(f"June ruling: MERGE {HEAD}")[0], 0)


@pytest.mark.parametrize(("key", "value"), [("head", OTHER), ("state", "closed")])
def test_a_moved_head_or_a_closed_pull_request_does_not_pass(
    github: _GitHub,
    run,
    key: str,
    value: str,
) -> None:
    github.rows = [_row(1, MERGE)]
    github.pull[key] = value
    code, answer = run()
    check_equal(code, 1)
    check_contains(str(answer["reasons"]), value)


def test_no_beads_file_never_passes(github: _GitHub, capsys: pytest.CaptureFixture[str]) -> None:
    github.rows = [_row(1, MERGE)]
    code = factory_ruling.main(["--pull-request", "5", "--head", HEAD])
    answer = json.loads(capsys.readouterr().out)
    check_equal((code, answer["reasons"]), (1, ["June form: NOT CHECKED"]))


@pytest.mark.parametrize(
    "text",
    [
        "no json",
        "{}",
        "[1]",
        '[{"id": "pilot-1", "comments_omitted": true}]',
        '[{"comments": [1]}]',
        '[{"id": "pilot-1", "comments": [{"id": "c"}]}]',
        '[{"id": "pilot-1", "comments": [{"text": "June ruling: HOLD"}]}]',
        '[{"comments": []}]',
    ],
)
def test_a_beads_file_with_another_shape_is_an_error(
    github: _GitHub, tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    github.rows = [_row(1, MERGE)]
    items = tmp_path / "items.json"
    items.write_text(text, encoding="utf-8")
    command = ["--pull-request", "5", "--head", HEAD, "--beads-file", str(items)]
    check_equal(factory_ruling.main(command), 2)
    check_contains(capsys.readouterr().err, "--beads-file")
    check_equal(factory_ruling.main([*command[:-1], str(tmp_path / "gone.json")]), 2)
    items.write_bytes(b"\xff\xfe")
    check_equal(factory_ruling.main(command), 2)


def test_a_short_head_is_wrong_usage(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        factory_ruling.main(["--pull-request", "5", "--head", "abc123"])
    check_equal(stop.value.code, 2)
    check_in("full SHA", capsys.readouterr().err)


def test_an_incomplete_file_list_is_no_answer(github: _GitHub) -> None:
    github.pull["files"] = 2
    check_equal(factory_ruling.main(["--pull-request", "5", "--head", HEAD]), 3)


@pytest.mark.parametrize(("error", "code"), [(OutsideError, 3), (LoginError, 4)])
def test_a_github_error_has_its_own_exit_code(
    monkeypatch: pytest.MonkeyPatch, error: type[OutsideError], code: int
) -> None:
    def fail(*_: str) -> str:
        detail = "gh failed"
        raise error(detail)

    monkeypatch.setattr(factory_ruling, "gh", fail)
    check_equal(factory_ruling.main(["--pull-request", "5", "--head", HEAD]), code)


@pytest.mark.parametrize(
    "first",
    [
        f"Factory ruling: HOLD {HEAD}.",
        f"**Factory ruling: HOLD** {HEAD}",
        f"Factory ruling - hold {HEAD}",
        f"Factory ruling: __HOLD__ {HEAD}",
        "Factory ruling: HOLD aaaaaaa",
        f"Factory ruling: HOLD until {OTHER} is reverted",
        "Factory ruling: HOLD",
    ],
)
def test_a_hold_in_another_form_still_holds(github: _GitHub, run, first: str) -> None:
    github.rows = [_row(1, first), _row(2, MERGE)]
    code, answer = run()
    check_equal((code, answer["reasons"]), (1, ["factory HOLD in force: [1]"]))
    github.rows.append(_row(3, REPLACED))
    check_equal(run()[0], 0)


@pytest.mark.parametrize(
    "row",
    [
        _row(1, f"Factory ruling: HOLD {OTHER}."),
        _row(1, "Factory ruling: HOLD", "NONE"),
        _row(1, "> Factory ruling: HOLD\n\nI asked again."),
        _row(1, f"Factory ruling: GRADE accept 7\nDo not hold {HEAD}."),
    ],
)
def test_a_text_that_is_no_hold_on_this_head(github: _GitHub, run, row: Json) -> None:
    github.rows = [row, _row(2, MERGE)]
    check_equal(run()[0], 0)


def test_a_line_separator_in_a_strange_comment_breaks_no_row(github: _GitHub, run) -> None:
    github.rows = [_row(1, "one\u2028two\x85three", "NONE"), _row(2, MERGE)]
    check_equal(run()[0], 0)


def _tracked() -> dict[str, str]:
    """
    Returns:
        The git mode of each tracked file. Mode 120000 is a link.
    """
    shown = git(ROOT, "ls-files", "-s", "-z")
    rows = [row.split("\t", 1) for row in shown.split("\0") if row]
    return {path: head.split()[0] for head, path in rows}


TRACKED = _tracked()
LINKS = {path for path, mode in TRACKED.items() if mode == "120000"}


def _steps(path: str) -> set[str]:
    """
    Returns:
        The path itself and each folder above it.
    """
    return {path, *(str(folder) for folder in PurePosixPath(path).parents)} - {"."}


def _touched(path: str) -> set[str]:
    """
    Returns:
        What GitHub can report when the content behind a path changes: each link on the way, and
        the real file.
    """
    found = _steps(path) & LINKS
    return found | {(ROOT / path).resolve().relative_to(ROOT).as_posix()}


def _programs() -> set[str]:
    """
    Returns:
        Each Python program that the charter tells the judge to run.
    """
    page = (ROOT / ".project-toolkit/factory/judge.md").read_text(encoding="utf-8")
    modules = re.findall(r"python3 -m ([\w.]+)", page)
    return {
        *re.findall(r"python3 (\S+\.py)", page),
        *(f"{module.replace('.', '/')}.py" for module in modules),
    }


def _modules(path: str) -> set[str]:
    """
    Returns:
        Each file of this repository that one file imports, with the packages above it.
    """
    names = set()
    for node in ast.walk(ast.parse((ROOT / path).read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            above = PurePosixPath(path).parts[: -node.level] if node.level else ()
            base = ".".join([*above, *filter(None, [node.module])])
            names |= {base, *(f"{base}.{alias.name}" for alias in node.names)}
    parts = [name.split(".") for name in names if name]
    bases = {"/".join(name[:at]) for name in parts for at in range(1, len(name) + 1)}
    guesses = {f"{base}{end}" for base in bases for end in (".py", "/__init__.py")}
    return {f"{folder}{guess}" for folder in factory_ruling.SEARCHED for guess in guesses} & set(
        TRACKED
    )


def test_a_judge_path_is_one_that_github_reports() -> None:
    """An entry behind a link never matches, and neither does an entry without a file."""
    paths = factory_ruling.JUDGE_PATHS
    check_equal([path for path in paths if (_steps(path) - {path}) & LINKS], [])
    missing = [path for path in paths if not any(name.startswith(path) for name in TRACKED)]
    # These files do not exist today. A new one would run before the checker's own import.
    check_equal(missing, ["scripts/ci.", "scripts/ci/__init__"])


def test_only_june_rules_on_each_program_of_the_charter_and_what_it_imports() -> None:
    programs = _programs()
    check_equal({PurePosixPath(path).stem for path in programs}, PROGRAMS)
    due, seen = {name for path in programs for name in _touched(path)}, set()
    while due:
        path = due.pop()
        seen.add(path)
        if path.endswith(".py"):
            used = {name for module in _modules(path) for name in _touched(module)}
            due |= used - seen
    check_in("src/claude/lib/github_core/checks_rollup.py", seen)
    check_in("scripts/recheck/tools.py", seen)
    check_equal({path for path in seen if not factory_ruling.judges_itself(path)}, set())


@pytest.mark.parametrize(
    "path",
    [
        ".claude/skills/github",
        ".claude/skills/review",
        ".claude/lib/github_core",
        "src/claude/skills/github/scripts/pr/json.py",
        "src/claude/lib/argparse/__init__.py",
        "src/claude/skills/github/scripts/pr/github_core.py",
        "src/claude/skills/review/scripts/json.py",
        "json.py",
        "scripts/recheck/tools/__init__.py",
        "scripts/ci.py",
        "src/claude/skills/pr/pr-review-config.yaml",
        "scripts/github_core/checks_rollup.py",
    ],
)
def test_only_june_rules_on_a_link_or_a_module_in_place_of_another(
    github: _GitHub, run, path: str
) -> None:
    github.rows = [_row(1, MERGE)]
    github.files = [[path, None]]
    check_equal(run()[0], 1)
    check_equal(run(f"June ruling: MERGE {HEAD}")[0], 0)


@pytest.mark.parametrize(
    ("path", "june"),
    [
        ("actions/get_workflow_runs.py", True),
        ("issue/get_issue_context.py", True),
        ("milestone/get_latest_semantic_milestone.py", True),
        ("notifications/get_actionable_items.py", True),
        ("pr/get_pr_context.py", True),
        ("reactions/review_thread_lookup.py", True),
        ("repo/get_branch_protection.py", True),
        ("url/url_validation.py", True),
        ("utils/extract_github_context.py", True),
        ("../SKILL.md", False),
        ("../../../../../tests/test_get_issue_context.py", False),
    ],
)
def test_june_rules_on_each_script_that_shows_the_judge_a_case(path: str, *, june: bool) -> None:
    """The judge reads a case with these scripts, so it must not approve a change to them."""
    name = posixpath.normpath(f"src/claude/skills/github/scripts/{path}")
    check_in(name, TRACKED)
    check_equal(factory_ruling.judges_itself(name), june)
