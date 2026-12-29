"""A pull request passes only on the base tests, or with a ruling on each edited one."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

import pytest

from scripts.grading import __main__ as cli
from scripts.grading import rulings, run, tree
from tests.grading.conftest import GATE, GATE_TEST, on_main, symlink_or_skip

if TYPE_CHECKING:
    from pathlib import Path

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

    assert record["verdict"] == "fail"
    assert record["restored"] == [TEST_FILE]
    assert record["broken"] == {
        f"{TEST_FILE}::test_a_change_runs": "failed",
        f"{TEST_FILE}::test_each_name_runs": "failed",
    }
    assert set(record["needs_ruling"]) == {TEST_FILE}


def test_a_test_that_only_grows_passes(repo: Repo) -> None:
    more = f"{GATE_TEST}\n\ndef test_two_changes_run():\n    assert should_run(['a', 'b'])\n"
    repo.commit({TEST_FILE: more})

    record = graded(repo)

    assert (record["verdict"], record["restored"]) == ("pass", [TEST_FILE])
    assert record["runs"].keys() == {"base", "merge"}


def test_a_change_without_a_grading_file_runs_nothing(repo: Repo) -> None:
    repo.commit({GATE_FILE: NEVER, "tests/test_new.py": "def test_new():\n    pass\n"})

    record = graded(repo)

    assert (record["verdict"], record["restored"], record["runs"]) == ("pass", [], {})


def test_a_deleted_or_renamed_test_still_grades(repo: Repo) -> None:
    repo.git("mv", TEST_FILE, "tests/test_other.py")
    repo.commit({GATE_FILE: NEVER})

    record = graded(repo)

    assert record["restored"] == [TEST_FILE]
    assert len(record["dropped_tests"][TEST_FILE]) == 3
    assert set(record["needs_ruling"]) == {TEST_FILE}


def test_a_new_conftest_cannot_steer_the_base_tests(repo: Repo) -> None:
    skip_all = (
        "import pytest\n\n\n@pytest.fixture(autouse=True)\ndef off():\n    pytest.skip('off')\n"
    )
    repo.commit({TEST_FILE: f"{GATE_TEST}\n", "tests/conftest.py": skip_all})

    record = graded(repo)

    assert record["left_out"] == ["tests/conftest.py"]
    assert record["broken"] == {}
    assert set(record["needs_ruling"]) == {"tests/conftest.py"}


def test_a_folder_in_the_place_of_a_test_does_not_stop_the_grade(repo: Repo) -> None:
    repo.git("rm", "-q", TEST_FILE)
    repo.commit({f"{TEST_FILE}/data.txt": "x", GATE_FILE: NEVER})

    record = graded(repo)

    assert record["left_out"] == [f"{TEST_FILE}/data.txt"]
    assert f"{TEST_FILE}::test_a_change_runs" in record["broken"]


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

    assert set(record["broken"]) == {"tests/test_low.py::test_low", "tests/test_high.py::test_high"}
    assert set(record["needs_ruling"]) == {"tests/helper_low.py"}


def test_a_test_from_a_shared_class_counts_for_the_file_that_uses_it(repo: Repo) -> None:
    contract = (
        "from app.gate import should_run\n\n\nclass Contract:\n    def test_runs(self):\n"
        "        assert should_run(['a'])\n"
    )
    user = "from tests.contract import Contract\n\n\nclass TestGate(Contract):\n    pass\n"
    on_main(repo, {"tests/contract.py": contract, "tests/test_user.py": user})
    repo.commit({GATE_FILE: NEVER, "tests/test_user.py": "def test_nothing():\n    pass\n"})

    record = graded(repo)

    assert record["broken"] == {"tests/test_user.py::TestGate::test_runs": "failed"}
    assert set(record["needs_ruling"]) == {"tests/test_user.py"}
    assert record["runs"]["again"]["code"] == 1


def test_a_new_package_cannot_take_the_place_of_a_restored_helper(repo: Repo) -> None:
    test = (
        "from app.gate import should_run\nfrom tests.helper import WANTED\n\n\n"
        "def test_wanted():\n    assert should_run(['a']) is WANTED\n"
    )
    on_main(repo, {"tests/helper.py": "WANTED = True\n", "tests/test_wanted.py": test})
    weak = "WANTED = False\n"
    repo.commit({GATE_FILE: NEVER, "tests/helper.py": weak, "tests/helper/__init__.py": weak})

    record = graded(repo)

    assert record["left_out"] == ["tests/helper/__init__.py"]
    assert record["broken"] == {"tests/test_wanted.py::test_wanted": "failed"}


def test_a_link_cannot_take_the_place_of_a_restored_helper(repo: Repo) -> None:
    helper = "from app.gate import should_run\n\nBAD = not should_run(['a'])\n"
    test = "from tests.helper import BAD\n\n\ndef test_bad():\n    assert not BAD\n"
    on_main(repo, {"tests/helper.py": helper, "tests/test_bad.py": test})
    symlink_or_skip(repo.path / "tests/helper", "../app/weak")
    repo.commit(
        {GATE_FILE: NEVER, "app/weak/__init__.py": "BAD = False\n", "tests/test_bad.py": "\n"}
    )

    record = graded(repo)

    assert record["left_out"] == ["tests/helper"]
    assert record["broken"] == {"tests/test_bad.py::test_bad": "failed"}
    assert "New files kept out of the run:\n  tests/helper\n" in cli.explain(record)


def test_the_code_under_test_cannot_reach_the_git_settings_of_the_caller(repo: Repo) -> None:
    plant = (
        "import subprocess\n\n\ndef test_plant():\n"
        "    subprocess.run(['git', 'config', 'core.hooksPath', '/planted'], check=True)\n"
    )
    on_main(repo, {"tests/test_plant.py": plant})
    repo.commit({"tests/test_plant.py": f"{plant}\n"})

    assert graded(repo)["verdict"] == "pass"
    assert "planted" not in repo.git("config", "--local", "--list")


def test_a_test_that_the_base_skips_is_listed(repo: Repo) -> None:
    skipped = (
        "import pytest\n\n\n@pytest.mark.skip\ndef test_skipped():\n    assert True\n\n\n"
        "def test_fine():\n    pass\n"
    )
    on_main(repo, {"tests/test_mixed.py": skipped})
    repo.commit({"tests/test_mixed.py": f"{skipped}\n"})

    assert graded(repo)["not_passed_on_base"] == ["tests/test_mixed.py::test_skipped"]


def test_a_case_that_is_gone_is_listed(repo: Repo) -> None:
    source = "NAMES = ['a', 'b']\n"
    test = (
        "import pytest\n\nfrom app.names import NAMES\n\n\n"
        "@pytest.mark.parametrize('name', NAMES)\ndef test_name(name):\n    assert name\n"
    )
    on_main(repo, {"app/names.py": source, "tests/test_names.py": test})
    repo.commit({"app/names.py": "NAMES = ['a']\n", "tests/test_names.py": f"{test}\n"})

    record = graded(repo)

    assert (record["verdict"], record["broken"]) == ("pass", {})
    assert record["vanished"] == ["tests/test_names.py::test_name[b]"]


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

    assert graded(repo)["broken"] == {"tests/test_scan.py::test_no_eval": "failed"}


def test_a_file_that_fails_on_the_base_needs_a_ruling(repo: Repo) -> None:
    red = "def test_red():\n    assert False\n"
    on_main(repo, {"tests/test_red.py": red})
    repo.commit({"tests/test_red.py": red.replace("False", "True")})

    record = graded(repo)

    assert record["not_graded"] == ["tests/test_red.py"]
    assert record["not_passed_on_base"] == ["tests/test_red.py::test_red"]
    assert set(record["needs_ruling"]) == {"tests/test_red.py"}


def test_a_run_that_does_not_end_never_passes(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})
    monkeypatch.setattr(run, "RUN_SECONDS", 0)

    record = graded(repo)

    assert "no result after 0 s" in record["runs"]["base"]["output"]
    assert set(record["needs_ruling"]) == {TEST_FILE}


def test_a_test_that_fails_one_time_does_not_count(repo: Repo, tmp_path: Path) -> None:
    flag = tmp_path / "seen"
    once = (
        f"import pathlib\n\nfrom app.gate import NEW\n\nFLAG = pathlib.Path({str(flag)!r})\n\n\n"
        "def test_once():\n    if NEW and not FLAG.exists():\n        FLAG.touch()\n"
        "        assert False\n"
    )
    on_main(repo, {GATE_FILE: f"NEW = False\n{GATE}", "tests/test_once.py": once})
    repo.commit({GATE_FILE: f"NEW = True\n{GATE}", "tests/test_once.py": f"{once}\n"})

    record = graded(repo)

    assert flag.exists()
    assert record["passed_on_rerun"] == ["tests/test_once.py::test_once"]
    assert (record["verdict"], record["broken"]) == ("pass", {})


def test_a_rerun_without_results_clears_nothing(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo.commit({TEST_FILE: f"{GATE_TEST}\n"})
    new, other = run.Test(TEST_FILE, "test_new"), run.Test(TEST_FILE, "test_other")
    seen: list[run.Outcomes] = [
        {new: {"NOTSET]": "skipped"}, other: {"": "passed"}},
        {new: {"bad]": "failed"}, other: {"": "passed"}},
        {},
    ]
    monkeypatch.setattr(run, "run_at", lambda *_, **__: (seen.pop(0), {"code": 0}))

    record = graded(repo)

    assert (record["broken"], record["passed_on_rerun"]) == (
        {f"{TEST_FILE}::test_new": "failed"},
        [],
    )
    assert set(record["needs_ruling"]) == {TEST_FILE}


def test_a_head_behind_the_base_does_not_undo_the_base(repo: Repo) -> None:
    repo.commit({"tests/test_gate.py": f"{GATE_TEST}\n"})
    repo.git("checkout", "-q", "main")
    newer = "from app.gate import should_run\n\n\ndef test_newer():\n    assert should_run(['a'])\n"
    repo.commit({"tests/test_newer.py": newer})
    repo.git("checkout", "-q", "work")

    record = graded(repo)

    assert (record["verdict"], record["restored"]) == ("pass", [TEST_FILE])


def test_the_clone_goes_away_and_the_checkout_stays(repo: Repo, tmp_path: Path) -> None:
    head = repo.commit({TEST_FILE: f"{GATE_TEST}\n"})

    graded(repo)

    assert not list((tmp_path / "runner").iterdir())
    assert (repo.git("rev-parse", "HEAD"), repo.git("status", "--short")) == (head, "")


def test_the_code_under_test_gets_no_login(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    names = ["GH_TOKEN", "GITHUB_TOKEN", "GITHUB_ENV", "ACTIONS_RUNTIME_TOKEN"]
    for name in names:
        monkeypatch.setenv(name, "planted")
    env = "import os\n\n\ndef test_env():\n    assert 'planted' not in os.environ.values()\n"
    on_main(repo, {"tests/test_env.py": env})
    repo.commit({"tests/test_env.py": f"{env}\n"})

    assert graded(repo)["not_passed_on_base"] == []


def comment(number: int, mark: str, data: object, **more: str) -> dict[str, object]:
    return {
        "id": number,
        "body": f"{mark}\n```json\n{json.dumps(data)}\n```",
        "author_association": "OWNER",
        "created_at": "2026-12-29T00:00:00Z",
        "updated_at": "2026-12-29T00:00:00Z",
        **more,
    }


def test_only_a_ruling_on_the_same_edit_lets_a_changed_test_pass(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    posted: list[dict[str, object]] = []
    monkeypatch.setattr(rulings, "gh", lambda *_: "\n".join(map(json.dumps, posted)))
    other = GATE.replace("bool(changed)", "len(changed) > 1")
    fitted = GATE_TEST.replace('["a"]) is True', '["a", "b"]) is True').replace("[name]", "[1, 2]")
    repo.commit({GATE_FILE: other, TEST_FILE: fitted})

    first = graded(repo, pull_request=7)
    assert first["verdict"] == "fail"

    posted.append(comment(1, rulings.DISPUTE, {"worker": "a", "files": first["digests"]}))
    posted.append(
        comment(2, rulings.RULING, {"dispute": "1", "verdict": "accept", "reviewer": "critic"})
    )
    accepted = graded(repo, pull_request=7)
    assert (accepted["verdict"], accepted["digests"]) == ("pass", {})
    assert set(accepted["accepted"]) == {TEST_FILE}

    repo.commit({TEST_FILE: f"{fitted}\n# One more edit after the ruling.\n"})
    assert graded(repo, pull_request=7)["verdict"] == "fail"


def test_the_command_names_the_files_and_the_next_step(
    repo: Repo, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER, TEST_FILE: f"{GATE_TEST}\n"})
    path = tmp_path / "record.json"

    assert cli.main(["--base", "main", "--record", str(path)]) == 1

    record = json.loads(path.read_text(encoding="utf-8"))
    shown = capsys.readouterr().out
    assert record["restored"] == [TEST_FILE]
    # The log redactor must not hide the digest that the worker has to quote.
    assert rulings.dispute_text(record["digests"]) in shown
    assert f"--base {record['base']} --head {record['head']}" in shown


def test_no_dispute_is_offered_after_the_last_one(repo: Repo) -> None:
    repo.commit({TEST_FILE: "", GATE_FILE: NEVER})
    record = graded(repo)
    record["disputes_used"] = rulings.MAX_DISPUTES

    shown = cli.explain(record)

    assert "Open an exception with the step `grade`" in shown
    assert rulings.DISPUTE not in shown


def test_a_conflict_with_the_base_is_bad_input(
    repo: Repo, capsys: pytest.CaptureFixture[str]
) -> None:
    repo.commit({GATE_FILE: NEVER})
    repo.git("checkout", "-q", "main")
    repo.commit({GATE_FILE: "def should_run(changed):\n    return True\n"})
    repo.git("checkout", "-q", "work")

    assert cli.main(["--base", "main"]) == 2
    assert "merge the base first" in capsys.readouterr().err


def test_an_unknown_commit_does_not_pass(repo: Repo) -> None:
    del repo
    assert cli.main(["--base", "no-such-branch"]) == 3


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

    assert cli.main(["--ci", "--record", str(path)]) == 1

    record = json.loads(path.read_text(encoding="utf-8"))
    assert (record["base"], record["head"], record["merge"]) == (base, head, merge)
    assert record["pull_request"] == 7

    monkeypatch.setenv("GITHUB_SHA", base)
    assert cli.main(["--ci"]) == 2


def test_ci_has_nothing_to_grade_on_a_push(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")

    assert cli.main(["--ci"]) == 0
