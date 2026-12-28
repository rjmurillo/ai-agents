"""The steps and the definitions of the recheck, on small repositories."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from typing import TYPE_CHECKING, NamedTuple, cast

import pytest
import yaml

from scripts.recheck import check, definitions, steps, tools
from scripts.recheck.steps import StepResult
from scripts.recheck.tools import Done, LoginError, OutsideError, RecheckError
from tests.lib.expectations import expect, expect_equal
from tests.recheck.small_repo import COLD, COUNTER, LOSSY, REPO, RESTART, Repo, judged, suite

if TYPE_CHECKING:
    from pathlib import Path

    from scripts.recheck.rows import Json, RawDefinition


class TestSteps:
    @staticmethod
    def test_each_file_runs_only_the_present_files_of_its_sort(repo: Repo) -> None:
        row: RawDefinition = {
            "id": "cold",
            "kind": "each-file",
            "condition": "cold",
            "touches": ["app/**/*.py"],
            "needs_text": ["print"],
            "steps": [{"name": "{file}", "run": ["{python}", "{file}"]}],
        }
        commit = repo.commit({"app/a.py": "print(1)\n", "app/b.py": "1 / 0\n"})
        files = ["app/a.py", "app/b.py", "app/gone.py"]
        definition = definitions.read_definition(row)
        found = steps.run_definition(definition, repo.path, commit, files)
        expect_equal([(item.name, item.problems) for item in found], [("app/a.py", ())])

    @staticmethod
    def test_late_data_reaches_the_next_process(repo: Repo) -> None:
        show = ["{python}", "-c", "print(open(r'{work}/in').read())"]
        row: RawDefinition = RESTART | {
            "steps": [
                {"name": "a", "write": {"in": "1"}, "run": show},
                {
                    "name": "b",
                    "append": {"in": "2"},
                    "run": show,
                    "expect": {"stdout_has": ["12"], "stdout_lacks": ["1\n"]},
                },
            ]
        }
        found = steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])
        expect_equal([item.problems for item in found], [(), ()])

    @staticmethod
    def test_an_input_outside_the_work_folder_is_refused(repo: Repo) -> None:
        row: RawDefinition = RESTART | {
            "steps": [{"name": "a", "write": {"../x": "1"}, "run": ["{python}", "-V"]}]
        }
        with pytest.raises(RecheckError, match="leaves the work folder"):
            steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])

    @staticmethod
    def test_a_traceback_fails_a_step_that_exits_zero() -> None:
        done = Done(0, "", steps.TRACEBACK + "\n")
        expect(
            "it printed a traceback" in steps.problems_of({}, done, "/x"),
            "the traceback must be a problem",
        )

    @staticmethod
    def test_a_token_at_the_cut_does_not_reach_the_evidence() -> None:
        token = "ghp_" + "a1B2" * 9
        output = f"{token} " + "x" * (steps.TAIL_CHARS - 10)
        done = Done(1, "", output)
        expect(
            token[-9:] not in "".join(steps.problems_of({}, done, "/x")),
            "no part of the token may stay",
        )

    @staticmethod
    def test_a_step_gets_no_module_path(tmp_path: Path) -> None:
        expect(
            "PYTHONPATH" not in steps.step_environment(tmp_path),
            "the step must not inherit PYTHONPATH",
        )

    @staticmethod
    @pytest.mark.skipif(os.name == "nt", reason="the stand-in is a shell script")
    @pytest.mark.parametrize("installed", [True, False])
    def test_an_interpreter_with_the_project_is_refused(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, installed: bool
    ) -> None:
        # Without site packages, no install of this test run can answer.
        start = f"PYTHONPATH='{REPO if installed else tmp_path}' exec '{sys.executable}' -S"
        stand_in = tmp_path / "python"
        stand_in.write_text(f'#!/bin/sh\n{start} "$@"\n', encoding="utf-8")
        stand_in.chmod(0o755)
        monkeypatch.setattr(sys, "executable", str(stand_in))
        if installed:
            with pytest.raises(RecheckError, match="has the project installed"):
                steps.refuse_installed_project()
        else:
            steps.refuse_installed_project()

    @staticmethod
    def test_a_python_that_hangs_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(steps, "STEP_TIMEOUT_SECONDS", 0)
        with pytest.raises(RecheckError, match="did not answer: no result"):
            steps.refuse_installed_project()

    @staticmethod
    def test_a_python_that_does_not_answer_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(sys, "executable", "/no/such/python-8520")
        with pytest.raises(RecheckError, match="did not answer"):
            steps.refuse_installed_project()

    @staticmethod
    def test_a_step_reads_its_standard_input_with_the_places_filled_in(repo: Repo) -> None:
        echo = "import sys; print(sys.stdin.read())"
        row: RawDefinition = RESTART | {
            "steps": [
                {
                    "name": "a",
                    "run": ["{python}", "-c", echo],
                    "stdin": "late {tree}",
                    "expect": {"stdout_has": ["late "], "stdout_lacks": ["{tree}"]},
                }
            ]
        }
        found = steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])
        expect_equal(found[0].problems, ())

    @staticmethod
    def test_a_step_that_hangs_fails(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(steps, "STEP_TIMEOUT_SECONDS", 0.5)
        row: RawDefinition = RESTART | {
            "steps": [{"name": "a", "run": ["{python}", "-c", "import time; time.sleep(9)"]}]
        }
        found = steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])
        expect_equal(found[0].problems, ("no result after 0.5 s",))

    @staticmethod
    def test_a_missing_program_is_not_a_failed_change(repo: Repo) -> None:
        row: RawDefinition = RESTART | {"steps": [{"name": "a", "run": ["no-such-program-8520"]}]}
        with pytest.raises(RecheckError, match="did not start"):
            steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])


class TestDefinitions:
    @staticmethod
    @pytest.mark.parametrize(
        ("glob", "path", "hit"),
        [
            ("scripts/**/*.py", "scripts/a.py", True),
            ("scripts/**/*.py", "scripts/a/b.py", True),
            ("scripts/*.py", "scripts/a/b.py", False),
            ("scripts/ci/drift_*.py", "scripts/ci/drift_x.py", True),
            ("a/**", "a/b/c.md", True),
            ("a.py", "aXpy", False),
            ("a.py", "a.py\n", False),
        ],
    )
    def test_globs(glob: str, path: str, *, hit: bool) -> None:
        expect_equal(bool(definitions.pattern_of(glob).match(path)), hit)

    @staticmethod
    @pytest.mark.parametrize(
        "change",
        [
            {"id": None},
            {"kind": "other"},
            {"touches": []},
            {"steps": []},
            {"steps": [{"name": "x"}]},
            {"condition": None},
            {"kind": "scheduled"},
            {"needs_txt": ["x"]},
            {"steps": [{"name": "x", "run": "ls"}]},
            {"steps": [{"name": "x", "run": ["ls"], "input": "y"}]},
            {"steps": [{"name": "x", "run": ["ls"], "write": None}]},
            {"steps": [{"name": "x", "run": ["ls"], "expect": {"exit": None}}]},
            {"steps": [{"name": "x", "run": ["ls"], "expect": {"exit": True}}]},
            {"steps": [{"name": "x", "run": ["ls"], "expect": {"stdout_has": "y"}}]},
            {"steps": [{"name": "x", "run": ["ls"], "expect": {"stdout_hass": ["y"]}}]},
        ],
    )
    def test_an_unusable_definition_is_refused(change: dict[str, Json]) -> None:
        with pytest.raises(RecheckError, match="not usable"):
            definitions.read_definition(cast("RawDefinition", {**RESTART, **change}))

    @staticmethod
    @pytest.mark.parametrize("text", ["{", "[]", '{"definitions": 3}', '{"definitions": [3]}'])
    def test_an_unreadable_file_is_refused(repo: Repo, text: str) -> None:
        repo.commit({definitions.DEFINITIONS: text})
        with pytest.raises(RecheckError, match="not readable"):
            definitions.load_definitions(repo.path, "HEAD")

    @staticmethod
    def test_an_id_that_repeats_is_refused(repo: Repo) -> None:
        repo.commit(suite(RESTART, RESTART))
        with pytest.raises(RecheckError, match="repeats an id"):
            definitions.load_definitions(repo.path, "HEAD")

    @staticmethod
    def test_a_broken_file_that_main_moved_since_is_not_repaired(repo: Repo) -> None:
        repo.commit(suite(COLD))
        merge = repo.commit({"app/job.py": "1 / 0\n"})
        repo.git("mv", "app/job.py", "app/moved.py")
        repo.commit({"note": "1"})
        found = judged(repo, merge)
        expect_equal(found["verdict"], "needs-person")
        expect("do not run at" in found["checks"][0]["evidence"], repr(found["checks"]))

    @staticmethod
    def test_a_merge_from_before_the_definitions_has_no_old_check(tmp_path: Path) -> None:
        empty = Repo(tmp_path / "empty")
        empty.commit({"a": "1"})
        merge = empty.commit({"a": "2"})
        expect_equal(definitions.replaced(empty.path, merge, ["a"], []), [])

    @staticmethod
    def test_the_committed_definitions_point_at_files_that_exist() -> None:
        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        for row in map(definitions.read_definition, rows["definitions"]):
            for glob in row.touches:
                expect(list(REPO.glob(glob)), f"{row.id}: no file matches {glob}")
            if row.workflow:
                flow = REPO / ".github/workflows" / row.workflow
                expect(
                    "schedule:" in flow.read_text(encoding="utf-8"),
                    "the workflow must have a schedule",
                )

    @staticmethod
    def test_each_scheduled_workflow_has_a_definition() -> None:
        flows = (REPO / ".github/workflows").glob("*.yml")
        timed = {
            flow.name
            for flow in flows
            if re.search(r"^  schedule:", flow.read_text(encoding="utf-8"), re.MULTILINE)
        }
        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        named = {row["workflow"] for row in rows["definitions"] if "workflow" in row}
        # The README says why: this one judges the others, and that one gets no scheduled run.
        expect_equal(timed - named, {"post-merge-recheck.yml", "pr-maintenance.yml"})
        expect_equal(named - timed, set())


@pytest.mark.skipif(os.name == "nt", reason="a hook that Windows starts in another way")
class TestCommittedRestart:
    """The committed definition on the committed hook, then with the committed bad change."""

    HOOK = ".claude/hooks/Stop/invoke_reflect_nudge.py"
    NEEDS = (".claude/hooks/Stop", ".claude/lib")

    def test_the_hook_passes_and_the_seeded_change_fails_after_a_restart(self, repo: Repo) -> None:
        for name in self.NEEDS:
            ignore = shutil.ignore_patterns("__pycache__")
            shutil.copytree(REPO / name, repo.path / name, ignore=ignore, dirs_exist_ok=True)
        good = repo.commit({"note": "1"})
        patch = REPO / "evals/post-merge-recheck/seeded-restart.patch"
        repo.git("apply", f"--include={self.HOOK}", str(patch))
        bad = repo.commit({"note": "2"})
        expect_equal(repo.git("diff", "--name-only", good, bad).splitlines(), [self.HOOK, "note"])

        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        row = next(item for item in rows["definitions"] if item["id"] == "nudge-hook-restart")
        definition = definitions.read_definition(row)
        found = steps.run_definition(definition, repo.path, good, [])
        expect_equal([item.problems for item in found], [()] * 4)
        found = steps.run_definition(definition, repo.path, bad, [])
        broken = [item.name for item in found if item.problems]
        expect("after a restart, the same session stays silent" in broken, repr(broken))
        expect("first stop event nudges" not in broken, repr(broken))

        repo.git("checkout", "-q", good)
        bad = repo.commit({".claude/lib/failure_classifier/classifier.py": "raise RuntimeError\n"})
        found = steps.run_definition(definition, repo.path, bad, [])
        expect_equal([bool(item.problems) for item in found], [True] * 4)

    @staticmethod
    @pytest.mark.parametrize(
        "name",
        [
            ".claude/hooks/invoke_dispatch_claude.py",
            ".claude/hooks/dispatch_groups.json",
            ".claude/lib/claude_hook_dispatch.py",
            ".claude/lib/claude_hook_protocol.py",
            ".claude/lib/hook_dispatch.py",
            ".claude/lib/hook_dispatch_protocol.py",
            ".claude/lib/hook_dispatch_timeout.py",
            ".claude/lib/output_capture.py",
            ".claude/lib/shim_loader.py",
        ],
    )
    def test_the_program_that_starts_the_hooks_is_covered(repo: Repo, name: str) -> None:
        for folder in (".claude/hooks", ".claude/lib"):
            ignore = shutil.ignore_patterns("__pycache__")
            shutil.copytree(REPO / folder, repo.path / folder, ignore=ignore, dirs_exist_ok=True)
        good = repo.commit({"note": "1"})
        bad = repo.commit({name: "raise RuntimeError\n"})
        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        row = next(item for item in rows["definitions"] if item["id"] == "hook-dispatch-restart")
        definition = definitions.read_definition(row)
        expect_equal(definitions.covered(definition, [name]), [name])
        found = steps.run_definition(definition, repo.path, good, [])
        expect_equal([item.problems for item in found], [()] * 2)
        found = steps.run_definition(definition, repo.path, bad, [])
        expect_equal([bool(item.problems) for item in found], [True, True])


class TestErrors:
    BROKEN: RawDefinition = RESTART | {
        "id": "broken",
        "steps": [{"name": "x", "run": ["no-such-program-8520"]}],
    }

    @pytest.mark.parametrize(("code", "verdict"), [(LOSSY, "fail"), (COUNTER + "#\n", None)])
    def test_a_check_that_cannot_start_does_not_hide_a_failure(
        self, repo: Repo, code: str, verdict: str | None
    ) -> None:
        repo.commit(suite(RESTART, self.BROKEN))
        merge = repo.commit({"app/job.py": code})
        if verdict:
            found = judged(repo, merge)
            expect_equal(found["verdict"], verdict)
            expect("no-such-program-8520" in found["note"], repr(found["note"]))
        else:
            with pytest.raises(
                RecheckError, match=r"no-such-program-8520'; finished restart: pass$"
            ):
                judged(repo, merge)

    @staticmethod
    def test_old_definitions_that_nobody_can_read_do_not_hide_a_failure(repo: Repo) -> None:
        repo.commit({definitions.DEFINITIONS: "{"})
        merge = repo.commit({"app/job.py": LOSSY})
        repo.commit(suite(RESTART))
        expect_equal(judged(repo, merge)["verdict"], "fail")

    @staticmethod
    @pytest.mark.parametrize(
        ("one", "other", "same"),
        [
            ("found 1 result", "found 3 results", False),
            ("process 4711", "process 98", False),
            ("process 4711", "process 5822", True),
            ("in 0.12 s", "in 11.5 s", True),
        ],
    )
    def test_a_small_count_is_a_part_of_the_result(one: str, other: str, *, same: bool) -> None:
        first, second = (check.signature(StepResult("x", (text,), 0.0)) for text in (one, other))
        expect_equal(first == second, same)

    @staticmethod
    @pytest.mark.parametrize(
        ("program", "code", "kind"),
        [("gh", 4, LoginError), ("gh", 1, OutsideError), ("git", 4, OutsideError)],
    )
    def test_only_gh_says_that_there_is_no_login(
        monkeypatch: pytest.MonkeyPatch, program: str, code: int, kind: type[RecheckError]
    ) -> None:
        monkeypatch.setattr(tools, "run_process", lambda *_, **__: Done(code, "", "x"))
        with pytest.raises(OutsideError) as caught:
            tools.call(program, "api")
        expect_equal(type(caught.value), kind)

    @staticmethod
    @pytest.mark.parametrize(
        ("errors", "kind"),
        [
            ([RecheckError("a"), RecheckError("b")], RecheckError),
            ([RecheckError("a"), OSError("b")], OutsideError),
            ([LoginError("a"), OutsideError("b")], LoginError),
        ],
    )
    def test_the_joined_error_has_the_kind_that_a_rerun_can_repair(
        errors: list[Exception], kind: type[RecheckError]
    ) -> None:
        with pytest.raises(RecheckError, match=r"^a; b$") as caught:
            tools.raise_joined(errors)
        expect_equal(type(caught.value), kind)


class TestColdHook:
    HOOK = ".claude/hooks/Stop/invoke_x.py"

    @pytest.mark.parametrize(
        ("line", "verdict"),
        [("[WARNING] x error: KeyError: 'a'", "fail"), ("x: nothing to do", "pass")],
    )
    def test_a_hook_that_reports_its_own_crash_is_not_a_pass(
        self, repo: Repo, line: str, verdict: str
    ) -> None:
        known = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        cold = next(item for item in known["definitions"] if item["id"] == "cold-hook")
        code = 'import sys\nif __name__ == "__main__":\n    '
        repo.commit(suite(cold) | {self.HOOK: f"{code}pass\n"})
        merge = repo.commit({self.HOOK: f"{code}print({line!r}, file=sys.stderr)\n"})
        expect_equal(judged(repo, merge)["verdict"], verdict)


class Job(NamedTuple):
    """The guard of a job, and the step that starts the recheck."""

    minutes: int
    guard: dict[str, Json]
    step_minutes: int
    run: str


class TestWorkflow:
    @staticmethod
    def jobs() -> dict[str, Job]:
        text = (REPO / ".github/workflows/post-merge-recheck.yml").read_text(encoding="utf-8")
        found = {}
        for name, job in yaml.safe_load(text)["jobs"].items():
            step = next(step for step in job["steps"] if "recheck.py" in step.get("run", ""))
            guard, minutes = job["steps"][0]["with"], job["timeout-minutes"]
            found[name] = Job(minutes, guard, step.get("timeout-minutes", minutes), step["run"])
        return found

    def test_both_jobs_name_the_same_merges(self) -> None:
        window = r"--(?:since-days|until-days|sample) \d+"
        found = {name: re.findall(window, job.run) for name, job in self.jobs().items()}
        expect_equal(len(found["recheck"]), 3)
        expect_equal(found["report"], found["recheck"])

    @pytest.mark.parametrize("name", ["recheck", "report"])
    def test_a_job_is_closed_in(self, name: str) -> None:
        guard = self.jobs()[name].guard
        expect_equal(guard["egress-policy"], "block")
        expect(guard["disable-sudo-and-containers"], repr(guard))

    def test_the_recheck_runs_out_of_time_before_its_job_does(self) -> None:
        job = self.jobs()["recheck"]
        expect(job.step_minutes < job.minutes, repr(job))
