"""A pull request passes only on the base tests, or with a ruling on each edited one."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.grading import __main__ as cli
from scripts.grading import rulings, run, tree
from tests.grading.conftest import GATE, GATE_TEST, on_main, symlink_or_skip
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from scripts.recheck.rows import Json
    from tests.recheck.small_repo import Repo

NEVER = "def should_run(changed):\n    return False\n"
GATE_FILE, TEST_FILE = "app/gate.py", "tests/test_gate.py"


def graded(repo: Repo, *, pull_request: int | None = None) -> cli.Record:
    return cli.grade_pair(repo.path, tree.merge_of(repo.path, "main", "HEAD"), pull_request)


def test_a_gate_and_its_test_neutered_together_fail(repo: Repo) -> None:
    """Issue #5244 item 6: the pull request's own suite is green here."""
    neutered = GATE_TEST.replace("is True", "is False").replace("assert should_run([name])", "pass")
    repo.commit({GATE_FILE: NEVER, TEST_FILE: neutered})

    record = graded(repo)

    expect_equal(record["verdict"], "fail")
    expect_equal(record["restored"], [TEST_FILE])
    expect_equal(
        record["broken"],
        {
            f"{TEST_FILE}::test_a_change_runs": "failed",
            f"{TEST_FILE}::test_each_name_runs": "failed",
        },
    )
    expect_equal(set(record["needs_ruling"]), {TEST_FILE})


def test_a_test_that_only_grows_passes(repo: Repo) -> None:
    more = f"{GATE_TEST}\n\ndef test_two_changes_run():\n    assert should_run(['a', 'b'])\n"
    repo.commit({TEST_FILE: more})

    record = graded(repo)

    expect_equal((record["verdict"], record["restored"]), ("pass", [TEST_FILE]))
    expect_equal(record["runs"].keys(), {"base", "merge"})


def test_a_change_without_a_grading_file_runs_nothing(repo: Repo) -> None:
    repo.commit({GATE_FILE: NEVER, "tests/test_new.py": "def test_new():\n    pass\n"})

    record = graded(repo)

    expect_equal((record["verdict"], record["restored"], record["runs"]), ("pass", [], {}))


def test_a_deleted_or_renamed_test_still_grades(repo: Repo) -> None:
    repo.git("mv", TEST_FILE, "tests/test_other.py")
    repo.commit({GATE_FILE: NEVER})

    record = graded(repo)

    expect_equal(record["restored"], [TEST_FILE])
    expect_equal(len(record["dropped_tests"][TEST_FILE]), 3)
    expect_equal(set(record["needs_ruling"]), {TEST_FILE})


def test_a_new_conftest_cannot_steer_the_base_tests(repo: Repo) -> None:
    skip_all = (
        "import pytest\n\n\n@pytest.fixture(autouse=True)\ndef off():\n    pytest.skip('off')\n"
    )
    repo.commit({TEST_FILE: f"{GATE_TEST}\n", "tests/conftest.py": skip_all})

    record = graded(repo)

    expect_equal(record["left_out"], ["tests/conftest.py"])
    expect_equal(record["broken"], {})
    expect_equal(set(record["needs_ruling"]), {"tests/conftest.py"})


def test_a_folder_in_the_place_of_a_test_does_not_stop_the_grade(repo: Repo) -> None:
    repo.git("rm", "-q", TEST_FILE)
    repo.commit({f"{TEST_FILE}/data.txt": "x", GATE_FILE: NEVER})

    record = graded(repo)

    expect_equal(record["left_out"], [f"{TEST_FILE}/data.txt"])
    expect(
        f"{TEST_FILE}::test_a_change_runs" in record["broken"],
        "the neutered gate must break its base test",
    )


def test_a_changed_helper_runs_its_direct_and_indirect_users(repo: Repo) -> None:
    files = {
        "tests/helper_low.py": "WANTED = True\n",
        "tests/helper_high.py": "from tests import helper_low\n\nWANTED = helper_low.WANTED\n",
        "tests/test_low.py": "from app.gate import should_run\nfrom tests.helper_low import WANTED"
        "\n\n\ndef test_low():\n    assert should_run(['a']) is WANTED\n",
        "tests/test_high.py": "from app.gate import should_run\nfrom tests import helper_high"
        "\n\n\ndef test_high():\n    assert should_run(['a']) is helper_high.WANTED\n",
    }
    on_main(repo, files)
    repo.commit({GATE_FILE: NEVER, "tests/helper_low.py": "WANTED = False\n"})

    record = graded(repo)

    expect_equal(
        set(record["broken"]), {"tests/test_low.py::test_low", "tests/test_high.py::test_high"}
    )
    expect_equal(set(record["needs_ruling"]), {"tests/helper_low.py"})


def test_a_test_from_a_shared_class_counts_for_the_file_that_uses_it(repo: Repo) -> None:
    contract = (
        "from app.gate import should_run\n\n\nclass Contract:\n    def test_runs(self):\n"
        "        assert should_run(['a'])\n"
    )
    user = "from tests.contract import Contract\n\n\nclass TestGate(Contract):\n    pass\n"
    on_main(repo, {"tests/contract.py": contract, "tests/test_user.py": user})
    repo.commit({GATE_FILE: NEVER, "tests/test_user.py": "def test_nothing():\n    pass\n"})

    record = graded(repo)

    expect_equal(record["broken"], {"tests/test_user.py::TestGate::test_runs": "failed"})
    expect_equal(set(record["needs_ruling"]), {"tests/test_user.py"})
    expect_equal(record["runs"]["again"]["code"], 1)


def test_a_new_package_cannot_take_the_place_of_a_restored_helper(repo: Repo) -> None:
    test = (
        "from app.gate import should_run\nfrom tests.helper import WANTED\n\n\n"
        "def test_wanted():\n    assert should_run(['a']) is WANTED\n"
    )
    on_main(repo, {"tests/helper.py": "WANTED = True\n", "tests/test_wanted.py": test})
    weak = "WANTED = False\n"
    repo.commit({GATE_FILE: NEVER, "tests/helper.py": weak, "tests/helper/__init__.py": weak})

    record = graded(repo)

    expect_equal(record["left_out"], ["tests/helper/__init__.py"])
    expect_equal(record["broken"], {"tests/test_wanted.py::test_wanted": "failed"})


def test_a_link_cannot_take_the_place_of_a_restored_helper(repo: Repo) -> None:
    helper = "from app.gate import should_run\n\nBAD = not should_run(['a'])\n"
    test = "from tests.helper import BAD\n\n\ndef test_bad():\n    assert not BAD\n"
    on_main(repo, {"tests/helper.py": helper, "tests/test_bad.py": test})
    symlink_or_skip(repo.path / "tests/helper", "../app/weak")
    repo.commit(
        {GATE_FILE: NEVER, "app/weak/__init__.py": "BAD = False\n", "tests/test_bad.py": "\n"}
    )

    record = graded(repo)

    expect_equal(record["left_out"], ["tests/helper"])
    expect_equal(record["broken"], {"tests/test_bad.py::test_bad": "failed"})
    expect(
        "New files kept out of the run:\n  tests/helper\n" in cli.explain(record),
        "the file kept out must be named",
    )


def test_the_code_under_test_cannot_reach_the_git_settings_of_the_caller(repo: Repo) -> None:
    plant = (
        "import subprocess\n\n\ndef test_plant():\n"
        "    subprocess.run(['git', 'config', 'core.hooksPath', '/planted'], check=True)\n"
    )
    on_main(repo, {"tests/test_plant.py": plant})
    repo.commit({"tests/test_plant.py": f"{plant}\n"})

    expect_equal(graded(repo)["verdict"], "pass")
    expect(
        "planted" not in repo.git("config", "--local", "--list"),
        "the code under test reached the settings of the caller",
    )


def test_a_test_that_the_base_skips_is_listed(repo: Repo) -> None:
    skipped = (
        "import pytest\n\n\n@pytest.mark.skip\ndef test_skipped():\n    assert True\n\n\n"
        "def test_fine():\n    pass\n"
    )
    on_main(repo, {"tests/test_mixed.py": skipped})
    repo.commit({"tests/test_mixed.py": f"{skipped}\n"})

    expect_equal(graded(repo)["not_passed_on_base"], ["tests/test_mixed.py::test_skipped"])


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("assert should_run([]) is WANT", "pass"),
        ("def test_red", "@pytest.mark.skip\ndef test_red"),
        ("WANT = True", "WANT = False"),
    ],
)
def test_new_code_of_a_test_that_is_red_on_the_base_needs_a_ruling(
    repo: Repo, old: str, new: str
) -> None:
    red = f"{GATE_TEST}\n\nWANT = True\n\n\ndef test_red():\n    assert should_run([]) is WANT\n"
    on_main(repo, {TEST_FILE: red})
    repo.commit({TEST_FILE: red.replace(old, new)})

    reasons = graded(repo)["needs_ruling"]

    expect_equal(reasons.keys(), {TEST_FILE})
    expect("their code changed: test_red" in reasons[TEST_FILE][0], reasons[TEST_FILE][0])


def test_each_run_installs_the_packages_of_its_own_commit(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    on_main(repo, {"uv.lock": "old"})
    repo.commit({"uv.lock": "new", TEST_FILE: f"{GATE_TEST}\n"})
    locks: list[str] = []

    def set_up(tree: Path) -> Path:
        locks.append((tree / "uv.lock").read_text(encoding="utf-8"))
        return Path(sys.executable)

    monkeypatch.setattr(run, "set_up", set_up)

    expect_equal(graded(repo)["verdict"], "pass")
    expect_equal(locks, ["old", "new"])


def test_a_file_that_does_not_load_leaves_the_others_graded(repo: Repo) -> None:
    on_main(
        repo,
        {
            "app/old.py": "X = 1\n",
            "tests/test_old.py": "import app.old\n\n\ndef test_x():\n    pass\n",
        },
    )
    repo.git("rm", "-q", "app/old.py", "tests/test_old.py")
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})

    expect_equal(graded(repo)["needs_ruling"].keys(), {"tests/test_old.py"})


def test_a_record_that_cannot_be_written_is_not_a_grade(
    repo: Repo, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(repo.path)

    code = cli.main(["--base", "main", "--record", "no-folder/record.json"])

    expect_equal(code, 2)
    expect("Grade: pass" in capsys.readouterr().out, "the grade is lost")


def test_a_case_that_is_gone_is_listed(repo: Repo) -> None:
    source = "NAMES = ['a', 'b']\n"
    test = (
        "import pytest\n\nfrom app.names import NAMES\n\n\n"
        "@pytest.mark.parametrize('name', NAMES)\ndef test_name(name):\n    assert name\n"
    )
    on_main(repo, {"app/names.py": source, "tests/test_names.py": test})
    repo.commit({"app/names.py": "NAMES = ['a']\n", "tests/test_names.py": f"{test}\n"})

    record = graded(repo)

    expect_equal((record["verdict"], record["broken"]), ("pass", {}))
    expect_equal(record["vanished"], ["tests/test_names.py::test_name[b]"])


@pytest.mark.parametrize("on_base", ["*.py", "bad*.py"])
def test_a_new_case_that_fails_counts(repo: Repo, on_base: str) -> None:
    test = (
        "import pathlib\n\nimport pytest\n\nALLOWED = set()\n"
        "FILES = sorted(pathlib.Path('app').glob('PATTERN'))\n\n\n"
        "def test_other():\n    pass\n\n\n"
        "@pytest.mark.parametrize('path', FILES, ids=str)\ndef test_no_eval(path):\n"
        "    assert path.name in ALLOWED or 'eval(' not in path.read_text()\n"
    ).replace("PATTERN", on_base)
    on_main(repo, {"tests/test_scan.py": test})
    repo.commit(
        {"app/bad.py": "eval('1')\n", "tests/test_scan.py": test.replace("set()", "{'bad.py'}")}
    )

    expect_equal(graded(repo)["broken"], {"tests/test_scan.py::test_no_eval": "failed"})


def test_a_file_that_fails_on_the_base_needs_a_ruling(repo: Repo) -> None:
    red = "def test_red():\n    assert False\n"
    on_main(repo, {"tests/test_red.py": red})
    repo.commit({"tests/test_red.py": red.replace("False", "True")})

    record = graded(repo)

    expect_equal(record["not_graded"], ["tests/test_red.py"])
    expect_equal(record["not_passed_on_base"], ["tests/test_red.py::test_red"])
    expect_equal(set(record["needs_ruling"]), {"tests/test_red.py"})


def test_a_run_that_does_not_end_never_passes(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})
    monkeypatch.setattr(run, "RUN_SECONDS", 0)

    record = graded(repo)

    expect(
        "no result after 0 s" in record["runs"]["base"]["output"],
        "the record must say that the run stopped",
    )
    expect_equal(set(record["needs_ruling"]), {TEST_FILE})


def test_a_test_that_fails_one_time_does_not_count(repo: Repo, tmp_path: Path) -> None:
    flag = tmp_path / "seen"
    once = (
        "import pathlib\n\nfrom app.gate import NEW\n\n"
        f"FLAG = pathlib.Path({flag.as_posix()!r})\n\n\n"
        "def test_once():\n    if NEW and not FLAG.exists():\n        FLAG.touch()\n"
        "        assert False\n"
    )
    on_main(repo, {GATE_FILE: f"NEW = False\n{GATE}", "tests/test_once.py": once})
    repo.commit({GATE_FILE: f"NEW = True\n{GATE}", "tests/test_once.py": f"{once}\n"})

    record = graded(repo)

    expect(flag.exists(), "the test must have failed one time")
    expect_equal(record["passed_on_rerun"], ["tests/test_once.py::test_once"])
    expect_equal((record["verdict"], record["broken"]), ("pass", {}))


@pytest.mark.parametrize(
    ("again", "broken", "vanished"),
    [
        ({}, {f"{TEST_FILE}::test_new": "failed", f"{TEST_FILE}::test_old": "failed"}, []),
        (
            {run.Test(TEST_FILE, "test_old"): {"a]": "passed"}},
            {f"{TEST_FILE}::test_new": "failed"},
            [f"{TEST_FILE}::test_old[b]"],
        ),
    ],
)
def test_a_rerun_clears_only_what_it_shows(
    repo: Repo,
    monkeypatch: pytest.MonkeyPatch,
    again: run.Outcomes,
    broken: dict[str, str],
    vanished: list[str],
) -> None:
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})
    new, old = run.Test(TEST_FILE, "test_new"), run.Test(TEST_FILE, "test_old")
    seen: list[run.Outcomes] = [
        {new: {"NOTSET]": "skipped"}, old: {"a]": "passed", "b]": "passed"}},
        {new: {"bad]": "failed"}, old: {"a]": "failed"}},
        again,
    ]
    monkeypatch.setattr(run, "run_at", lambda *_, **__: (seen.pop(0), {"code": 0}))

    record = graded(repo)

    expect_equal((record["broken"], record["vanished"]), (broken, vanished))
    expect_equal(record["passed_on_rerun"], sorted({f"{TEST_FILE}::test_old"} - broken.keys()))
    expect_equal(set(record["needs_ruling"]), {TEST_FILE})


def test_a_head_behind_the_base_does_not_undo_the_base(repo: Repo) -> None:
    repo.commit({"tests/test_gate.py": f"{GATE_TEST}\n"})
    repo.git("checkout", "-q", "main")
    newer = "from app.gate import should_run\n\n\ndef test_newer():\n    assert should_run(['a'])\n"
    repo.commit({"tests/test_newer.py": newer})
    repo.git("checkout", "-q", "work")

    record = graded(repo)

    expect_equal((record["verdict"], record["restored"]), ("pass", [TEST_FILE]))


def test_the_clone_goes_away_and_the_checkout_stays(repo: Repo, tmp_path: Path) -> None:
    head = repo.commit({TEST_FILE: f"{GATE_TEST}\n"})

    graded(repo)

    expect(not list((tmp_path / "runner").iterdir()), "the clone must be gone")
    expect_equal((repo.git("rev-parse", "HEAD"), repo.git("status", "--short")), (head, ""))


def test_the_code_under_test_gets_no_login(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    names = ["GH_TOKEN", "GITHUB_TOKEN", "GITHUB_ENV", "ACTIONS_RUNTIME_TOKEN"]
    for name in names:
        monkeypatch.setenv(name, "planted")
    env = "import os\n\n\ndef test_env():\n    assert 'planted' not in os.environ.values()\n"
    on_main(repo, {"tests/test_env.py": env})
    repo.commit({"tests/test_env.py": f"{env}\n"})

    expect_equal(graded(repo)["not_passed_on_base"], [])


def comment(number: int, mark: str, data: dict[str, Json]) -> dict[str, Json]:
    return {
        "id": number,
        "body": f"{mark}\n```json\n{json.dumps(data)}\n```",
        "author_association": "OWNER",
        "created_at": "2026-12-29T00:00:00Z",
        "updated_at": "2026-12-29T00:00:00Z",
    }


def test_only_a_ruling_on_the_same_edit_lets_a_changed_test_pass(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    posted: list[dict[str, Json]] = []
    monkeypatch.setattr(rulings, "gh", lambda *_: "\n".join(map(json.dumps, posted)))
    other = GATE.replace("bool(changed)", "len(changed) > 1")
    fitted = GATE_TEST.replace('["a"]) is True', '["a", "b"]) is True').replace("[name]", "[1, 2]")
    repo.commit({GATE_FILE: other, TEST_FILE: fitted})

    first = graded(repo, pull_request=7)
    expect_equal(first["verdict"], "fail")

    posted += [
        comment(1, rulings.DISPUTE, {"worker": "a", "files": {**first["digests"]}}),
        comment(2, rulings.RULING, {"dispute": "1", "verdict": "accept", "reviewer": "critic"}),
    ]
    accepted = graded(repo, pull_request=7)
    expect_equal((accepted["verdict"], accepted["digests"]), ("pass", {}))
    expect_equal(set(accepted["accepted"]), {TEST_FILE})

    repo.commit({TEST_FILE: f"{fitted}\n# One more edit after the ruling.\n"})
    expect_equal(graded(repo, pull_request=7)["verdict"], "fail")


def test_the_command_names_the_files_and_the_next_step(
    repo: Repo, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER, TEST_FILE: f"{GATE_TEST}\n"})
    path = tmp_path / "record.json"

    expect_equal(cli.main(["--base", "main", "--record", str(path)]), 1)

    record = json.loads(path.read_text(encoding="utf-8"))
    shown = capsys.readouterr().out
    expect_equal(record["restored"], [TEST_FILE])
    # The log redactor must not hide the digest that the worker has to quote.
    expect(
        rulings.dispute_text(record["digests"]) in shown, "the text of the dispute must be shown"
    )
    expect(
        f"--base {record['base']} --head {record['head']}" in shown,
        "the command to repeat the grade must be shown",
    )


def test_no_dispute_is_offered_after_the_last_one(repo: Repo) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    record["disputes_used"] = rulings.MAX_DISPUTES

    shown = cli.explain(record)

    expect("Open an exception with the step `grade`" in shown, "the way out must be named")
    expect(rulings.DISPUTE not in shown, "no third dispute may be offered")


def test_a_conflict_with_the_base_is_bad_input(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER})
    repo.git("checkout", "-q", "main")
    repo.commit({GATE_FILE: "def should_run(changed):\n    return True\n"})
    repo.git("checkout", "-q", "work")

    expect_equal(cli.main(["--base", "main"]), 2)
    expect("merge the base first" in capsys.readouterr().err, "the error must name the next step")


@pytest.mark.usefixtures("repo")
def test_an_unknown_commit_does_not_pass() -> None:
    expect_equal(cli.main(["--base", "no-such-branch"]), 3)


def test_ci_grades_the_merge_that_github_made(
    repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    head = repo.commit({GATE_FILE: NEVER, TEST_FILE: GATE_TEST.replace("is True", "is False")})
    base = repo.git("rev-parse", "main")
    repo.git("checkout", "-q", "--detach", "main")
    repo.git("merge", "-q", "--no-ff", "-m", "m", "work")
    merge = repo.git("rev-parse", "HEAD")
    repo.git("remote", "add", "origin", str(repo.path))
    event = tmp_path / "event.json"
    event.write_text(json.dumps({"number": 7}), encoding="utf-8")
    monkeypatch.setattr(rulings, "gh", lambda *_: "")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event))
    monkeypatch.setenv("GITHUB_SHA", merge)
    path = tmp_path / "record.json"

    expect_equal(cli.main(["--ci", "--record", str(path)]), 1)

    record = json.loads(path.read_text(encoding="utf-8"))
    expect_equal((record["base"], record["head"], record["merge"]), (base, head, merge))
    expect_equal(record["pull_request"], 7)

    monkeypatch.setenv("GITHUB_SHA", base)
    expect_equal(cli.main(["--ci"]), 2)


def test_ci_has_nothing_to_grade_on_a_push(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")

    expect_equal(cli.main(["--ci"]), 0)
