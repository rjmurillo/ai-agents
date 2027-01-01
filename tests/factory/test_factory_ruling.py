"""The ruling check lets a head merge only on a ruling that counts."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.factory import factory_ruling
from scripts.recheck.tools import LoginError, OutsideError
from tests.factory.factory_helpers import check_contains, check_equal, check_in, check_true
from tests.factory.test_import_closure import import_closure

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.recheck.rows import Json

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
        self.files: list[list[str | None]] = [["docs/a.md", None]]
        self.pull: dict[str, Json] = {"state": "open", "head": HEAD, "files": 1}

    def gh(self, *args: str) -> str:
        path = next(arg for arg in args if arg.startswith("repos/"))
        if "/comments" in path:
            return "\n".join(json.dumps(row, ensure_ascii=False) for row in self.rows)
        if "/files" in path:
            return "\n".join(json.dumps(pair) for pair in self.files)
        return json.dumps(self.pull)


@pytest.fixture
def github(monkeypatch: pytest.MonkeyPatch) -> _GitHub:
    fake = _GitHub()
    monkeypatch.setattr(factory_ruling, "gh", fake.gh)
    return fake


@pytest.fixture
def run(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Give a call of the command with June's answers as Beads comments."""

    def call(*june: str, head: str = HEAD) -> tuple[int, dict[str, Json]]:
        items = tmp_path / "items.json"
        comments = [{"id": f"c{at}", "text": text} for at, text in enumerate(june)]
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


def test_a_june_hold_wins_over_a_factory_merge(github: _GitHub, run) -> None:
    github.rows = [_row(1, MERGE)]
    code, answer = run(f"June ruling: HOLD {HEAD}. Rebase first.", f"June ruling: MERGE {HEAD}")
    check_equal((code, answer["reasons"]), (1, ["June HOLD in force: ['c0']"]))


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


def test_the_judge_paths_exist() -> None:
    for path in factory_ruling.JUDGE_PATHS:
        check_true(path, holds=(factory_ruling.ROOT / path).exists())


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
        '[{"comments": [{"id": "c"}]}]',
    ],
)
def test_a_beads_file_with_another_shape_is_an_error(
    github: _GitHub, tmp_path: Path, text: str
) -> None:
    github.rows = [_row(1, MERGE)]
    items = tmp_path / "items.json"
    items.write_text(text, encoding="utf-8")
    command = ["--pull-request", "5", "--head", HEAD, "--beads-file", str(items)]
    check_equal(factory_ruling.main(command), 2)
    check_equal(factory_ruling.main([*command[:-1], str(tmp_path / "gone.json")]), 2)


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
        "Factory ruling: HOLD aaaaaaa",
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


def test_only_june_rules_on_each_module_that_the_checker_runs() -> None:
    entry = factory_ruling.ROOT / "scripts/factory/factory_ruling.py"
    used = {path for path in import_closure([entry]) if not path.endswith("__init__.py")}
    check_equal({path for path in used if not path.startswith(factory_ruling.JUDGE_PATHS)}, set())


def test_each_judge_path_exists() -> None:
    paths = factory_ruling.JUDGE_PATHS
    check_equal([path for path in paths if not (factory_ruling.ROOT / path).exists()], [])
