"""The verdicts of the recheck on small repositories, for steps and for scheduled runs."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from scripts.recheck import check, definitions
from scripts.recheck.tools import OutsideError
from tests.lib.expectations import expect, expect_equal
from tests.recheck.fake_gh import row
from tests.recheck.small_repo import (
    COLD,
    COUNTER,
    FORGETFUL,
    RESTART,
    Repo,
    judged,
    suite,
)

if TYPE_CHECKING:
    from scripts.recheck.rows import RawDefinition


class TestVerdicts:
    @staticmethod
    def test_a_change_that_keeps_its_state_passes(repo: Repo) -> None:
        row = judged(repo, repo.commit({"app/job.py": COUNTER + "# more\n"}))
        expect_equal((row["verdict"], row["checks"][0]["steps"], row["issues"]), ("pass", 2, [3]))

    @staticmethod
    def test_a_change_that_forgets_its_state_fails_on_the_restart_only(repo: Repo) -> None:
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        expect_equal(row["verdict"], "fail")
        expect(
            "restart: stdout lacks 'again'" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )
        expect(
            "start: stdout lacks 'first'" not in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_failure_that_was_there_before_is_not_the_change_s_fault(repo: Repo) -> None:
        repo.commit({"app/job.py": FORGETFUL})
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL + "# more\n"}))
        expect_equal(row["verdict"], "broken-before")

    @staticmethod
    def test_a_failure_that_main_repaired_since_does_not_blame_the_merge_now(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": FORGETFUL})
        repo.commit({"app/job.py": COUNTER})
        row = judged(repo, merge)
        expect_equal(row["verdict"], "fixed-since")
        expect(
            "restart: stdout lacks 'again'" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    @pytest.mark.parametrize(
        ("later", "text"), [({}, "no such step"), ({"app/new.py": "print(1)\n"}, "do not fail at")]
    )
    def test_a_new_file_has_no_parent_result_to_blame_the_merge_with(
        repo: Repo, later: dict[str, str], text: str
    ) -> None:
        repo.commit(suite(COLD))
        merge = repo.commit({"app/new.py": "raise SystemExit(2)\n"})
        if later:
            repo.commit(later)
        row = judged(repo, merge)
        expect_equal(row["verdict"], "needs-person")
        expect(text in row["checks"][0]["evidence"], repr(row["checks"][0]["evidence"]))

    @staticmethod
    def test_a_merge_that_removes_what_the_check_runs_is_not_uncovered(repo: Repo) -> None:
        repo.commit(suite(COLD))
        (repo.path / "app/job.py").unlink()
        row = judged(repo, repo.commit({}))
        expect_equal(row["verdict"], "needs-person")
        expect(
            "since the merge, this check does not run: app/job.py" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_merge_that_removes_one_command_and_edits_another_is_not_a_pass(repo: Repo) -> None:
        repo.commit(suite(COLD) | {"app/old.py": "print(1)\n", "app/data.py": "print(1)\n"})
        (repo.path / "app/old.py").unlink()
        row = judged(repo, repo.commit({"app/job.py": COUNTER + "# more\n"}))
        expect_equal(row["verdict"], "needs-person")
        expect(
            row["checks"][0]["evidence"].endswith("not run: app/old.py"),
            "the evidence must name the deleted file",
        )

    @staticmethod
    def test_a_command_that_leaves_the_check_beside_an_edited_one_is_not_a_pass(repo: Repo) -> None:
        cold: RawDefinition = COLD | {"needs_text": ["print"]}
        repo.commit(suite(cold) | {"app/other.py": "print(1)\n"})
        row = judged(repo, repo.commit({"app/other.py": "1 / 0\n", "app/job.py": COUNTER + "#\n"}))
        expect_equal(row["verdict"], "needs-person")
        expect(
            row["checks"][0]["evidence"].endswith("not run: app/other.py"),
            "the evidence must name the file that did not run",
        )

    @staticmethod
    def test_a_removal_beside_an_older_failure_is_named(repo: Repo) -> None:
        repo.commit(suite(COLD) | {"app/old.py": "print(1)\n", "app/bad.py": "1 / 0\n"})
        (repo.path / "app/old.py").unlink()
        row = judged(repo, repo.commit({"app/bad.py": "2 / 0\n"}))
        expect_equal(row["verdict"], "needs-person")
        expect(
            "not run: app/old.py\napp/bad.py: exit 1" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_failure_that_main_has_for_another_reason_goes_to_a_person(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": "raise ValueError('one')\n"})
        repo.commit({"app/job.py": "raise ValueError('two')\n"})
        row = judged(repo, merge)
        expect_equal(row["verdict"], "needs-person")
        expect(
            "with another output" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_number_that_differs_in_each_run_does_not_hide_a_break(repo: Repo) -> None:
        text = "import os, time; raise ValueError(object(), os.getpid(), time.time_ns())\n"
        expect_equal(judged(repo, repo.commit({"app/job.py": text}))["verdict"], "fail")

    @staticmethod
    def test_a_removal_beside_a_repaired_failure_is_named(repo: Repo) -> None:
        repo.commit(suite(COLD) | {"app/old.py": "print(1)\n"})
        (repo.path / "app/old.py").unlink()
        merge = repo.commit({"app/job.py": "1 / 0\n"})
        repo.commit({"app/job.py": COUNTER})
        row = judged(repo, merge)
        expect_equal(row["verdict"], "fixed-since")
        expect(
            "not run: app/old.py" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_repaired_break_beside_one_that_stays_is_named(repo: Repo) -> None:
        repo.commit(suite(COLD))
        merge = repo.commit({"app/job.py": "1 / 0\n", "app/new.py": "2 / 0\n"})
        repo.commit({"app/job.py": COUNTER})
        row = judged(repo, merge)
        expect_equal(row["verdict"], "fixed-since")
        evidence = row["checks"][0]["evidence"]
        expect("no such step to compare with\napp/new.py: " in evidence, repr(evidence))
        expect("\napp/job.py: " in evidence.split("do not fail at")[1], repr(evidence))

    @staticmethod
    def test_a_repaired_break_does_not_hide_one_that_stays(repo: Repo) -> None:
        repo.commit(suite(COLD) | {"app/other.py": "print(1)\n"})
        merge = repo.commit({"app/job.py": "1 / 0\n", "app/other.py": "2 / 0\n"})
        repo.commit({"app/job.py": COUNTER})
        row = judged(repo, merge)
        expect_equal(row["verdict"], "fail")
        evidence = row["checks"][0]["evidence"]
        expect_equal([evidence.count(f"app/{name}.py: ") for name in ("job", "other")], [1, 1])

    @staticmethod
    def test_the_folder_of_a_run_does_not_make_two_failures_differ(repo: Repo) -> None:
        text = "import pathlib; raise ValueError(pathlib.Path(__file__).resolve())\n"
        row = judged(repo, repo.commit({"app/job.py": text}))
        expect_equal(row["verdict"], "fail")
        expect(
            "{folder}/tree/app/job.py" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    def test_a_removed_file_that_no_step_ran_does_not_change_a_pass(repo: Repo) -> None:
        repo.commit(suite(COLD | {"needs_text": ["print"]}) | {"app/note.py": "x = 1\n"})
        (repo.path / "app/note.py").unlink()
        expect_equal(judged(repo, repo.commit({"app/job.py": COUNTER + "#\n"}))["verdict"], "pass")


class TestMissingModule:
    @staticmethod
    @pytest.mark.parametrize("name", ["scripts.x", "openai", "job"])
    def test_a_module_that_this_environment_can_lack_goes_to_a_person(
        repo: Repo, name: str
    ) -> None:
        text = f"raise ModuleNotFoundError({f'No module named {name!r}'!r})\n"
        row = judged(repo, repo.commit({"app/job.py": text}))
        expect_equal(row["verdict"], "needs-person")
        expect(
            "can lack a module" in row["checks"][0]["evidence"], repr(row["checks"][0]["evidence"])
        )

    @staticmethod
    @pytest.mark.parametrize("path", ["app/helper.py", "app/helper/__init__.py"])
    def test_a_module_that_the_merge_deleted_is_its_fault(repo: Repo, path: str) -> None:
        repo.commit({path: "", "app/job.py": "import helper\n" + COUNTER})
        (repo.path / path).unlink()
        row = judged(repo, repo.commit({"app/job.py": "import helper\n" + COUNTER + "#\n"}))
        expect_equal(row["verdict"], "fail")
        expect(
            "No module named 'helper'" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )

    @staticmethod
    @pytest.mark.parametrize(
        ("name", "path"),
        [
            ("scripts", "scripts/other.py"),
            ("scripts", "docs/scripts/note.md"),
            ("scripts.tool", "skill/scripts/tool.py"),
            ("openai", "docs/openai/old.md"),
            ("openai", "docs/openai"),
        ],
    )
    def test_an_unrelated_deletion_does_not_make_a_missing_module_its_fault(
        repo: Repo, name: str, path: str
    ) -> None:
        repo.commit({path: "", "scripts/tool.py": ""})
        (repo.path / path).unlink()
        text = f"raise ModuleNotFoundError({f'No module named {name!r}'!r})\n"
        expect_equal(judged(repo, repo.commit({"app/job.py": text}))["verdict"], "needs-person")


class TestEvidence:
    @staticmethod
    def test_the_evidence_names_each_step_that_broke(repo: Repo) -> None:
        row = judged(repo, repo.commit({"app/job.py": "print('?')\n"}))
        expect_equal(row["checks"][0]["evidence"].count("stdout lacks"), 2)

    @staticmethod
    def test_a_change_no_definition_covers_is_not_a_pass(repo: Repo) -> None:
        row = judged(repo, repo.commit({"README.md": "y"}))
        expect_equal((row["verdict"], row["checks"]), ("uncovered", []))

    @staticmethod
    def test_the_worker_s_environment_does_not_reach_the_steps(
        repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GH_TOKEN", "do-not-pass-on")
        code = "import os; print('first' if 'GH_TOKEN' not in os.environ else 'leak')\n"
        row = judged(repo, repo.commit({"app/job.py": code + COUNTER.replace('"first"', '""')}))
        expect_equal(row["verdict"], "pass")

    @staticmethod
    @pytest.mark.parametrize(
        ("found", "verdict"),
        [
            (["pass", "fail"], "fail"),
            (["fixed-since", "fail"], "fail"),
            (["needs-person", "fixed-since"], "fixed-since"),
            (["pass", "needs-person"], "needs-person"),
            (["pass", "broken-before"], "broken-before"),
            (["pass", "pending"], "pass"),
            (["pending"], "pending"),
            ([], "uncovered"),
        ],
    )
    def test_the_worst_check_decides(found: list[str], verdict: str) -> None:
        expect_equal(check.overall([row(item)["checks"][0] for item in found]), verdict)

    @staticmethod
    def test_a_definition_whose_file_is_not_there_yet_does_not_apply(repo: Repo) -> None:
        repo.commit(suite(RESTART | {"needs_files": ["app/later.py"]}))
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        expect_equal((row["verdict"], row["checks"]), ("uncovered", []))


class TestTrust:
    @staticmethod
    def test_the_definitions_come_from_the_tip_of_main(repo: Repo) -> None:
        merge = repo.commit({"app/job.py": COUNTER + "#\n"})
        tip = repo.commit({"README.md": "z"})
        expect_equal(definitions.trusted_commit(repo.path, merge, tip), tip)

    @staticmethod
    def test_a_merge_that_edits_the_definitions_is_judged_by_the_old_ones(repo: Repo) -> None:
        soft: RawDefinition = RESTART | {"steps": RESTART["steps"][:1]}
        row = judged(repo, repo.commit(suite(soft) | {"app/job.py": FORGETFUL}))
        expect_equal(row["definitions_from"], repo.git("rev-parse", "HEAD^1"))
        expect_equal(row["verdict"], "fail")

    @staticmethod
    @pytest.mark.parametrize(
        ("later", "code", "verdict"),
        [
            (suite(RESTART | {"steps": RESTART["steps"][:1]}), FORGETFUL, "needs-person"),
            (suite(COLD | {"touches": ["other/*.py"]}), FORGETFUL, "needs-person"),
            (suite(RESTART | {"condition": "x"}), FORGETFUL, "fail"),
            (suite(RESTART, COLD), COUNTER + "#\n", "pass"),
        ],
    )
    def test_a_later_merge_cannot_soften_a_check_in_silence(
        repo: Repo, later: dict[str, str], code: str, verdict: str
    ) -> None:
        merge = repo.commit({"app/job.py": code})
        repo.commit(later)
        expect_equal(judged(repo, merge)["verdict"], verdict)

    @staticmethod
    def test_a_merge_that_moves_the_definitions_away_is_judged_by_the_old_ones(repo: Repo) -> None:
        repo.git("mv", definitions.DEFINITIONS, "gone.json")
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        expect_equal(row["verdict"], "fail")

    @staticmethod
    @pytest.mark.parametrize(
        ("path", "held"),
        [
            ("scripts/recheck/check.py", True),
            ("scripts/ci/post_merge_recheck.py", True),
            ("evals/post-merge-recheck/definitions.json", True),
            ("scripts/redact_secrets.py", True),
            ("scripts/ci/merge_tree_materialization.py", True),
            ("scripts/cli_exec.py", True),
            ("scripts/cli_exec/__init__.py", True),
            ("scripts/__init__.py", True),
            ("scripts/cli_exec.abi3.so", True),
            ("scripts/__pycache__/cli_exec.cpython-314.pyc", True),
            ("scripts/__pycache__/__init__.cpython-314.pyc", True),
            ("scripts/ci/__pycache__/merge_tree_materialization.cpython-314.pyc", True),
            ("scripts/__pycache__/other.cpython-314.pyc", False),
            ("scripts/ci/__init__.py", True),
            ("scripts/ci/__init__.pyc", True),
            ("scripts/ci.py", True),
            ("scripts.py", True),
            ("scripts/ci/other.py", False),
            ("scripts/other/__init__.py", False),
            (".gitignore", False),
            ("scripts/cli_exec_other.py", False),
            (".github/workflows/post-merge-recheck.yml", True),
            ("scripts/recheck_other.py", False),
        ],
    )
    def test_protected_paths(path: str, *, held: bool) -> None:
        expect_equal(definitions.is_protected(path), held)


def run_row(when: str, conclusion: str, head: str) -> dict[str, str]:
    return {
        "created_at": when,
        "conclusion": conclusion,
        "head_sha": head,
        "html_url": f"https://example.invalid/{when}",
    }


class TestScheduled:
    OLD, NEW = "2026-12-19T00:00:00Z", "2026-12-21T00:00:00Z"

    @staticmethod
    def judge(repo: Repo, monkeypatch: pytest.MonkeyPatch, *runs: tuple[str, str]) -> str:
        before = repo.git("rev-parse", "HEAD")
        merge = repo.commit({"nightly/a.py": "1"})
        rows = [run_row(at, end, merge if at > "2026-12-20" else before) for at, end in runs]
        monkeypatch.setattr(check, "gh", lambda *_: json.dumps({"workflow_runs": rows}))
        return str(judged(repo, merge)["verdict"])

    @pytest.mark.parametrize(
        ("old", "new", "verdict"),
        [
            ("success", "success", "pass"),
            ("success", "failure", "needs-person"),
            ("failure", "failure", "broken-before"),
            ("failure", "success", "pass"),
        ],
    )
    def test_the_first_run_after_the_merge_decides(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch, old: str, new: str, verdict: str
    ) -> None:
        expect_equal(self.judge(repo, monkeypatch, (self.NEW, new), (self.OLD, old)), verdict)

    @staticmethod
    def test_it_asks_only_for_finished_scheduled_runs_on_main(
        repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        asked: list[str] = []

        def answer(*args: str) -> str:
            asked.append(args[-1])
            return json.dumps({"workflow_runs": []})

        monkeypatch.setattr(check, "gh", answer)
        judged(repo, repo.commit({"nightly/a.py": "1"}))
        for part in ("nightly.yml/runs", "event=schedule", "branch=main", "status=completed"):
            expect(part in asked[0], repr(asked[0]))

    def test_a_cancelled_run_says_nothing(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        later = ("2026-12-22T00:00:00Z", "success")
        runs = ((self.OLD, "success"), (self.NEW, "cancelled"), later)
        expect_equal(self.judge(repo, monkeypatch, *runs), "pass")

    def test_a_job_that_never_finishes_after_the_merge_needs_a_person(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        runs = ((self.OLD, "success"), (self.NEW, "cancelled"))
        expect_equal(self.judge(repo, monkeypatch, *runs), "needs-person")

    def test_the_latest_earlier_run_is_the_one_to_compare_with(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        oldest = ("2026-12-18T00:00:00Z", "success")
        runs = (oldest, (self.OLD, "failure"), (self.NEW, "failure"))
        expect_equal(self.judge(repo, monkeypatch, *runs), "broken-before")

    def test_a_later_run_does_not_hide_the_first_one(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        later = ("2026-12-22T00:00:00Z", "success")
        runs = ((self.OLD, "success"), (self.NEW, "failure"), later)
        expect_equal(self.judge(repo, monkeypatch, *runs), "needs-person")

    @pytest.mark.parametrize(
        ("run", "verdict"), [((OLD, "success"), "pending"), ((NEW, "failure"), "needs-person")]
    )
    def test_only_a_run_that_did_not_happen_yet_is_pending(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch, run: tuple[str, str], verdict: str
    ) -> None:
        expect_equal(self.judge(repo, monkeypatch, run), verdict)

    def test_a_run_that_does_not_hold_the_merge_does_not_count(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        old = repo.git("rev-parse", "HEAD")
        rows = [run_row(self.NEW, "success", head) for head in ("0" * 40, old)]
        monkeypatch.setattr(check, "gh", lambda *_: json.dumps({"workflow_runs": rows}))
        expect_equal(judged(repo, repo.commit({"nightly/a.py": "1"}))["verdict"], "pending")

    @staticmethod
    def test_no_answer_from_github_is_not_a_verdict(
        repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def refuse(*_: str) -> str:
            message = "down"
            raise OutsideError(message)

        monkeypatch.setattr(check, "gh", refuse)
        with pytest.raises(OutsideError):
            judged(repo, repo.commit({"nightly/a.py": "1"}))
        both = {"nightly/a.py": "2", "app/job.py": COUNTER + "# more\n"}
        with pytest.raises(OutsideError, match="down"):
            judged(repo, repo.commit(both))
        found = judged(repo, repo.commit({"nightly/a.py": "3", "app/job.py": FORGETFUL}))
        expect_equal([found["verdict"], len(found["checks"])], ["fail", 1])


class TestSeededChange:
    """The defect of ``seeded-restart.patch``, on a job small enough to test both ways.

    Python salts the hash of a string per process. A name made from it holds for as long as
    the process lives, which is all that a test in one process can see.
    """

    CODE = """\
import pathlib

def run():
    state = pathlib.Path.home() / f"seen-{hash('job'):x}"
    text = "again" if state.exists() else "first"
    state.write_text("x")
    return text

if __name__ == "__main__":
    print(run())
"""

    def test_a_test_in_one_process_passes_and_the_recheck_fails(
        self, repo: Repo, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        source = tmp_path / "job.py"
        source.write_text(self.CODE, encoding="utf-8")
        spec = importlib.util.spec_from_file_location("job", source)
        if spec is None or spec.loader is None:
            pytest.fail("the job has no loader")
        job = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(job)
        expect_equal([job.run(), job.run()], ["first", "again"])
        monkeypatch.undo()
        row = judged(repo, repo.commit({"app/job.py": self.CODE}))
        expect_equal(row["verdict"], "fail")
        expect(
            "restart: stdout lacks 'again'" in row["checks"][0]["evidence"],
            repr(row["checks"][0]["evidence"]),
        )
