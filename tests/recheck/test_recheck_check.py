"""The recheck on small repositories: definitions, steps, scheduled runs, and verdicts."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

from scripts.recheck import check, definitions, steps
from scripts.recheck.tools import OutsideError, RecheckError

REPO = Path(__file__).resolve().parents[2]
COUNTER = """\
import pathlib, sys
state = pathlib.Path.home() / "seen"
print("again" if state.exists() else "first")
state.write_text("x")
"""
#: Works in one process only: nothing reaches the home folder.
FORGETFUL = "print('first')\n"
RESTART = {
    "id": "restart",
    "kind": "steps",
    "condition": "a restart",
    "touches": ["app/*.py"],
    "steps": [
        {"name": "start", "run": ["{python}", "app/job.py"], "expect": {"stdout_has": ["first"]}},
        {"name": "restart", "run": ["{python}", "app/job.py"], "expect": {"stdout_has": ["again"]}},
    ],
}
SCHEDULED = {
    "id": "nightly",
    "kind": "scheduled",
    "condition": "the scheduled run",
    "workflow": "nightly.yml",
    "touches": ["nightly/**"],
}


class Repo:
    """A repository on disk with one commit per call."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(self.path), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    def commit(self, files: dict[str, str]) -> str:
        for name, text in files.items():
            target = self.path / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")
        return self.git("rev-parse", "HEAD")


def suite(*rows: dict[str, Any]) -> dict[str, str]:
    return {definitions.DEFINITIONS: json.dumps({"definitions": list(rows)})}


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    made = Repo(tmp_path / "repo")
    made.commit(suite(RESTART, SCHEDULED) | {"app/job.py": COUNTER, "README.md": "x"})
    return made


def judged(repo: Repo, commit: str) -> dict[str, Any]:
    merge = check.Merge(7, commit, "2026-12-20T00:00:00Z", (3,))
    return check.check_merge(repo.path, merge, repo.git("rev-parse", "HEAD"))


class TestVerdicts:
    def test_a_change_that_keeps_its_state_passes(self, repo: Repo) -> None:
        row = judged(repo, repo.commit({"app/job.py": COUNTER + "# more\n"}))
        assert (row["verdict"], row["checks"][0]["steps"], row["issues"]) == ("pass", 2, [3])

    def test_a_change_that_forgets_its_state_fails_on_the_restart_only(self, repo: Repo) -> None:
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        assert row["verdict"] == "fail"
        assert "restart: stdout lacks 'again'" in row["checks"][0]["evidence"]
        assert "start: stdout lacks 'first'" not in row["checks"][0]["evidence"]

    def test_a_failure_that_was_there_before_is_not_the_change_s_fault(self, repo: Repo) -> None:
        repo.commit({"app/job.py": FORGETFUL})
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL + "# more\n"}))
        assert row["verdict"] == "broken-before"

    def test_a_change_no_definition_covers_is_not_a_pass(self, repo: Repo) -> None:
        row = judged(repo, repo.commit({"README.md": "y"}))
        assert (row["verdict"], row["checks"]) == ("uncovered", [])

    def test_the_worker_s_environment_does_not_reach_the_steps(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("GH_TOKEN", "do-not-pass-on")
        code = "import os; print('first' if 'GH_TOKEN' not in os.environ else 'leak')\n"
        row = judged(repo, repo.commit({"app/job.py": code + COUNTER.replace('"first"', '""')}))
        assert row["verdict"] == "pass"

    @pytest.mark.parametrize(
        ("found", "verdict"),
        [
            (["pass", "fail"], "fail"),
            (["pass", "broken-before"], "broken-before"),
            (["pass", "pending"], "pass"),
            (["pending"], "pending"),
            ([], "uncovered"),
        ],
    )
    def test_the_worst_check_decides(self, found: list[str], verdict: str) -> None:
        assert check.overall([{"verdict": item} for item in found]) == verdict

    def test_a_definition_whose_file_is_not_there_yet_does_not_apply(self, repo: Repo) -> None:
        repo.commit(suite(RESTART | {"needs_files": ["app/later.py"]}))
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        assert (row["verdict"], row["checks"]) == ("uncovered", [])


class TestTrust:
    def test_the_definitions_come_from_the_tip_of_main(self, repo: Repo) -> None:
        merge = repo.commit({"app/job.py": COUNTER + "#\n"})
        tip = repo.commit({"README.md": "z"})
        assert definitions.trusted_commit(repo.path, merge, tip) == tip

    def test_a_merge_that_edits_the_definitions_is_judged_by_the_old_ones(self, repo: Repo) -> None:
        soft = RESTART | {"steps": RESTART["steps"][:1]}
        row = judged(repo, repo.commit(suite(soft) | {"app/job.py": FORGETFUL}))
        assert row["definitions_from"] == repo.git("rev-parse", "HEAD^1")
        assert row["verdict"] == "fail"

    def test_a_merge_that_moves_the_definitions_away_is_judged_by_the_old_ones(
        self, repo: Repo
    ) -> None:
        repo.git("mv", definitions.DEFINITIONS, "gone.json")
        row = judged(repo, repo.commit({"app/job.py": FORGETFUL}))
        assert row["verdict"] == "fail"

    @pytest.mark.parametrize(
        ("path", "held"),
        [
            ("scripts/recheck/check.py", True),
            ("scripts/ci/post_merge_recheck.py", True),
            ("evals/post-merge-recheck/definitions.json", True),
            ("scripts/recheck_other.py", False),
        ],
    )
    def test_protected_paths(self, path: str, held: bool) -> None:
        assert definitions.is_protected(path) is held


def run_row(when: str, conclusion: str, head: str) -> dict[str, str]:
    return {
        "created_at": when,
        "conclusion": conclusion,
        "head_sha": head,
        "html_url": f"https://example.invalid/{when}",
    }


class TestScheduled:
    OLD, NEW = "2026-12-19T00:00:00Z", "2026-12-21T00:00:00Z"

    def judge(self, repo: Repo, monkeypatch: pytest.MonkeyPatch, *runs: tuple[str, str]) -> str:
        before = repo.git("rev-parse", "HEAD")
        merge = repo.commit({"nightly/a.py": "1"})
        rows = [run_row(at, end, merge if at > "2026-12-20" else before) for at, end in runs]
        monkeypatch.setattr(check, "gh", lambda *_: json.dumps({"workflow_runs": rows}))
        return str(judged(repo, merge)["verdict"])

    @pytest.mark.parametrize(
        ("old", "new", "verdict"),
        [
            ("success", "success", "pass"),
            ("success", "failure", "fail"),
            ("failure", "failure", "broken-before"),
            ("failure", "success", "pass"),
        ],
    )
    def test_the_first_run_after_the_merge_decides(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch, old: str, new: str, verdict: str
    ) -> None:
        assert self.judge(repo, monkeypatch, (self.NEW, new), (self.OLD, old)) == verdict

    def test_a_cancelled_run_says_nothing(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        later = ("2026-12-22T00:00:00Z", "success")
        runs = ((self.OLD, "success"), (self.NEW, "cancelled"), later)
        assert self.judge(repo, monkeypatch, *runs) == "pass"

    def test_a_later_run_does_not_hide_the_first_one(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        later = ("2026-12-22T00:00:00Z", "success")
        runs = ((self.OLD, "success"), (self.NEW, "failure"), later)
        assert self.judge(repo, monkeypatch, *runs) == "fail"

    @pytest.mark.parametrize("runs", [[(OLD, "success")], [(NEW, "failure")]])
    def test_without_a_run_to_judge_or_compare_it_waits(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch, runs: list[tuple[str, str]]
    ) -> None:
        assert self.judge(repo, monkeypatch, *runs) == "pending"

    def test_a_run_that_does_not_hold_the_merge_does_not_count(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rows = [run_row(self.NEW, "success", "0" * 40)]
        monkeypatch.setattr(check, "gh", lambda *_: json.dumps({"workflow_runs": rows}))
        assert judged(repo, repo.commit({"nightly/a.py": "1"}))["verdict"] == "pending"

    def test_no_answer_from_github_is_not_a_verdict(
        self, repo: Repo, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def refuse(*_: str) -> str:
            raise OutsideError("down")

        monkeypatch.setattr(check, "gh", refuse)
        with pytest.raises(OutsideError):
            judged(repo, repo.commit({"nightly/a.py": "1"}))


class TestSteps:
    def test_each_file_runs_only_the_present_files_of_its_sort(self, repo: Repo) -> None:
        row = {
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
        assert [(item.name, item.problems) for item in found] == [("app/a.py", ())]

    def test_late_data_reaches_the_next_process(self, repo: Repo) -> None:
        show = ["{python}", "-c", "print(open(r'{work}/in').read())"]
        row = RESTART | {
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
        assert [item.problems for item in found] == [(), ()]

    def test_an_input_outside_the_work_folder_is_refused(self, repo: Repo) -> None:
        row = RESTART | {
            "steps": [{"name": "a", "write": {"../x": "1"}, "run": ["{python}", "-V"]}]
        }
        with pytest.raises(RecheckError, match="leaves the work folder"):
            steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])

    def test_a_traceback_fails_a_step_that_exits_zero(self) -> None:
        done = subprocess.CompletedProcess([], 0, "", steps.TRACEBACK + "\n")
        assert "it printed a traceback" in steps.problems_of({}, done)

    def test_a_step_that_hangs_fails(self, repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(steps, "STEP_TIMEOUT_SECONDS", 0.5)
        row = RESTART | {
            "steps": [{"name": "a", "run": ["{python}", "-c", "import time; time.sleep(9)"]}]
        }
        found = steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])
        assert found[0].problems == ("no result after 0.5 s",)

    def test_a_missing_program_is_not_a_failed_change(self, repo: Repo) -> None:
        row = RESTART | {"steps": [{"name": "a", "run": ["no-such-program-8520"]}]}
        with pytest.raises(RecheckError, match="did not start"):
            steps.run_definition(definitions.read_definition(row), repo.path, "HEAD", [])


class TestDefinitions:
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
    def test_globs(self, glob: str, path: str, hit: bool) -> None:
        assert bool(definitions.pattern_of(glob).match(path)) is hit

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
        ],
    )
    def test_an_unusable_definition_is_refused(self, change: dict[str, Any]) -> None:
        with pytest.raises(RecheckError, match="not usable"):
            definitions.read_definition(RESTART | change)

    @pytest.mark.parametrize("text", ["{", "[]", '{"definitions": 3}', '{"definitions": [3]}'])
    def test_an_unreadable_file_is_refused(self, repo: Repo, text: str) -> None:
        repo.commit({definitions.DEFINITIONS: text})
        with pytest.raises(RecheckError, match="not readable"):
            definitions.load_definitions(repo.path, "HEAD")

    def test_an_id_that_repeats_is_refused(self, repo: Repo) -> None:
        repo.commit(suite(RESTART, RESTART))
        with pytest.raises(RecheckError, match="repeats an id"):
            definitions.load_definitions(repo.path, "HEAD")

    def test_the_committed_definitions_point_at_files_that_exist(self) -> None:
        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        for row in map(definitions.read_definition, rows["definitions"]):
            for glob in row.touches:
                assert list(REPO.glob(glob)), f"{row.id}: {glob} matches nothing"
            if row.workflow:
                flow = REPO / ".github/workflows" / row.workflow
                assert "schedule:" in flow.read_text(encoding="utf-8")


class TestSeededChange:
    """The seeded change passes the hook's own tests and breaks when the hook restarts."""

    PARTS = (".claude/hooks/Stop", ".claude/lib", "scripts/failure_classifier")

    @pytest.fixture
    def hooks(self, tmp_path: Path) -> Repo:
        made = Repo(tmp_path / "hooks")
        for part in self.PARTS:
            if (REPO / part).is_dir():
                skip = shutil.ignore_patterns("__pycache__")
                shutil.copytree(REPO / part, made.path / part, ignore=skip)
        rows = json.loads((REPO / definitions.DEFINITIONS).read_text(encoding="utf-8"))
        only = [row for row in rows["definitions"] if row["id"] == "nudge-hook-restart"]
        made.commit(suite(*only))
        return made

    def test_the_recheck_catches_it(self, hooks: Repo) -> None:
        patch = REPO / "evals/post-merge-recheck/seeded-restart.patch"
        hooks.git("apply", str(patch))
        row = judged(hooks, hooks.commit({}))
        assert row["verdict"] == "fail"
        assert "after a restart, the same session stays silent" in row["checks"][0]["evidence"]

    def test_the_unchanged_hook_passes(self, hooks: Repo) -> None:
        row = judged(hooks, hooks.commit({".claude/hooks/Stop/note.md": "x"}))
        assert row["verdict"] == "pass"
