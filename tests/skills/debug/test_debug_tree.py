"""How the gates compare the code of a red run, a green run, and now."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.debug.support import (
    BROKEN,
    CHECK,
    EVIDENCE,
    FIXED,
    OK,
    RECORD,
    SCRIPT,
    SIGNATURE,
    USAGE,
    Done,
    call,
    expect_in,
    fix,
    git,
    green,
    ok,
    prove_cause,
    record,
    reproduced,
    start,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_a_different_command_cannot_verify_the_fix(repo: Path) -> None:
    reproduced(repo)
    fix(repo)
    ok(repo, "run", "--as", "after", "--", sys.executable, "-c", "print('ok')")
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("same command", done.stdout)


def test_a_new_kind_of_failure_after_the_fix_is_not_green(repo: Path) -> None:
    reproduced(repo)
    ok(repo, "fix", "--change", "break it another way", "--no-test", "none")
    (repo / "check.py").write_text("raise SystemExit(3)\n", encoding="utf-8")
    expect_equal(call(repo, "run", "--as", "after", "--", *CHECK).returncode, EVIDENCE)
    expect_in("does not exit 0", call(repo, "check", "--gate", "done").stdout)


def test_green_without_a_change_is_a_gap_unless_the_fix_is_outside_the_tree(repo: Path) -> None:
    flag = repo.parent / "flag"
    flag.write_text("x", encoding="utf-8")
    seen = f"b=os.path.exists({flag.as_posix()!r})"
    probe = f"import os,sys; {seen}; print('BOOM' if b else 'ok'); sys.exit(b)"
    command = [sys.executable, "-c", probe]
    start(repo)
    ok(repo, "run", "--as", "before", "--", *command)
    prove_cause(repo)
    ok(repo, "fix", "--change", "remove flag", "--no-test", "config")
    flag.unlink()
    ok(repo, "run", "--as", "after", "--", *command)
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("no file changed", done.stdout)
    ok(repo, "fix", "--change", "remove flag", "--no-test", "config", "--outside-tree", "a flag")
    ok(repo, "run", "--as", "after", "--", *command)
    # Nothing shows that the flag, and not chance, turned the check green.
    expect_in("VERDICT: ATTESTED", ok(repo, "check", "--gate", "done"))


def test_it_works_outside_a_git_repository(tmp_path: Path) -> None:
    (tmp_path / "check.py").write_text(BROKEN, encoding="utf-8")
    if Done(["git", "rev-parse", "--git-dir"], tmp_path).returncode == OK:
        pytest.skip("the temporary directory sits inside a git repository")
    start(tmp_path)
    ok(tmp_path, "run", "--as", "before", "--", *CHECK)
    prove_cause(tmp_path)
    fix(tmp_path)
    ok(tmp_path, "run", "--as", "after", "--", *CHECK)
    # Without git, no snapshot shows that the code changed.
    expect_in("VERDICT: ATTESTED", ok(tmp_path, "check", "--gate", "done"))


def test_reverting_the_fix_after_the_green_run_reopens_the_gate(repo: Path) -> None:
    green(repo)
    (repo / "check.py").write_text(BROKEN, encoding="utf-8")
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("changed after the last green run", done.stdout)


def test_a_commit_of_the_verified_code_keeps_the_verdict(repo: Path) -> None:
    green(repo)
    git(repo, "commit", "-aqm", "fix")
    expect_in("VERDICT: PROVEN", ok(repo, "check", "--gate", "done"))


def test_the_script_leaves_the_index_and_objects_alone(repo: Path) -> None:
    (repo / "new.py").write_text("x = 1\n", encoding="utf-8")
    before = (git(repo, "status", "--porcelain"), git(repo, "count-objects"))
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    expect_equal((git(repo, "status", "--porcelain"), git(repo, "count-objects")), before)


def test_a_log_that_the_check_writes_is_not_a_code_change(repo: Path) -> None:
    noisy = "import sys,time; open('app.log','a').write(str(time.time_ns())); "
    (repo / "check.py").write_text(noisy + BROKEN, encoding="utf-8")
    git(repo, "commit", "-aqm", "noisy")
    reproduced(repo)
    ok(repo, "fix", "--change", "none", "--no-test", "none")
    call(repo, "run", "--as", "after", "--", *CHECK)
    expect_in("no file changed", call(repo, "check", "--gate", "done").stdout)
    (repo / "check.py").write_text(noisy + FIXED, encoding="utf-8")
    ok(repo, "run", "--as", "after", "--", *CHECK)
    expect_in("VERDICT: PROVEN", ok(repo, "check", "--gate", "done"))


def test_a_file_only_the_green_run_writes_is_not_a_fix(repo: Path) -> None:
    flag = repo.parent / "flag"
    flag.write_text("x", encoding="utf-8")
    (repo / "ok.stamp").write_text("old", encoding="utf-8")
    (repo / "check.py").write_text(
        f"import os,time\nif os.path.exists({flag.as_posix()!r}):\n    print('BOOM')\n"
        "    raise SystemExit(1)\nopen('ok.stamp','w').write(str(time.time_ns()))\n",
        encoding="utf-8",
    )
    reproduced(repo)
    ok(repo, "fix", "--change", "nothing", "--no-test", "none")
    flag.unlink()
    expect_in("NOT_COUNTED: ok.stamp", ok(repo, "run", "--as", "after", "--", *CHECK))
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("no file changed", done.stdout)


def test_a_git_failure_is_an_error_and_not_a_weaker_check(repo: Path) -> None:
    green(repo)
    path = repo / ".project-toolkit" / "scratch" / "debug" / "record.json"
    path.write_text(json.dumps(record(repo) | {"base": "0" * 40}), encoding="utf-8")
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, USAGE)
    expect_in("git diff-index failed", done.stderr)


DAMAGED_INDEX = "open('.git/index', 'wb').write(b'damaged')\n"
# The index is copied before git reads it, so this one fails in the script and not in git.
UNREADABLE_INDEX = (
    "import os\nif os.path.isfile('.git/index'):\n"
    "    os.remove('.git/index')\n    os.mkdir('.git/index')\n"
)


def _break_git_during(repo: Path, damage: str) -> None:
    # The command itself does the damage, so only the snapshot after it fails.
    code = (repo / "check.py").read_text(encoding="utf-8")
    (repo / "check.py").write_text(damage + code, encoding="utf-8")


@pytest.mark.parametrize("damage", [DAMAGED_INDEX, UNREADABLE_INDEX])
def test_a_finished_run_survives_a_git_failure_as_an_experiment(repo: Path, damage: str) -> None:
    start(repo)
    _break_git_during(repo, damage)
    done = call(repo, "run", "--as", "before", "--", *CHECK)
    expect_equal(done.returncode, USAGE)
    expect_in("R1 is only an experiment: run `before` again.", done.stderr)
    kept = record(repo)
    runs = [(run["as"], run["hits"], run["tail"], run["code"]) for run in kept["runs"]]
    expect_equal(runs, [("experiment", 3, "BOOM", None)])
    expect_equal(kept["ignored"], [])


def test_a_run_without_a_snapshot_does_not_verify_the_fix(repo: Path) -> None:
    reproduced(repo)
    fix(repo)
    _break_git_during(repo, DAMAGED_INDEX)
    expect_equal(call(repo, "run", "--as", "after", "--", *CHECK).returncode, USAGE)
    (repo / ".git" / "index").unlink()
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("the reproduction did not run again after the fix", done.stdout)


def test_a_repository_without_a_commit_still_compares_code(repo: Path) -> None:
    fresh = repo.parent / "fresh"
    fresh.mkdir()
    git(fresh, "init", "-q")
    (fresh / "check.py").write_text(BROKEN, encoding="utf-8")
    green(fresh)
    expect_in("VERDICT: PROVEN", ok(fresh, "check", "--gate", "done"))


def test_the_default_record_stays_out_of_git_status(repo: Path) -> None:
    (repo / ".gitignore").unlink()
    git(repo, "commit", "-aqm", "no ignore file")
    start(repo)
    expect_equal(git(repo, "status", "--porcelain"), "")


def test_an_experiment_on_a_scratch_copy_uses_the_first_record(repo: Path) -> None:
    start(repo)
    path = repo / ".project-toolkit" / "scratch" / "debug" / "record.json"
    copy = repo.parent / "copy"
    copy.mkdir()
    (copy / "check.py").write_text(FIXED, encoding="utf-8")
    ok(copy, "run", "--as", "experiment", "--record", str(path), "--", *CHECK)
    expect_equal(record(repo)["runs"][0]["hits"], 0)


def test_the_done_gate_names_the_files_that_changed(repo: Path) -> None:
    green(repo)
    expect_in("CHANGED: check.py between", ok(repo, "check", "--gate", "done"))


def test_a_record_inside_the_tree_is_neither_code_nor_a_result(repo: Path) -> None:
    for step in (
        ("start", "--expected", "ok", "--actual", "boom", "--signature", SIGNATURE),
        ("run", "--as", "before", "--", *CHECK),
        ("run", "--as", "before", "--", *CHECK),
    ):
        out = ok(repo, step[0], "--record", "bug.json", *step[1:])
        expect("NOT_COUNTED" not in out, out)
    saved = json.loads((repo / "bug.json").read_text(encoding="utf-8"))
    expect_equal([run["code"] for run in saved["runs"]], [{}, {}])


@pytest.mark.skipif(sys.platform == "win32", reason="a shell hook")
def test_no_hook_of_the_repository_runs(repo: Path) -> None:
    hook = repo / ".git" / "hooks" / "post-index-change"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\ntouch ../hook-ran\n", encoding="utf-8")
    hook.chmod(0o755)
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    expect(not (repo.parent / "hook-ran").exists(), "the hook ran")


def test_a_step_recorded_during_a_run_survives_it(repo: Path) -> None:
    start(repo)
    step = [sys.executable, str(SCRIPT), "hypothesis", "--claim", "c"]
    step += ["--if-true", "a", "--if-false", "b"]
    (repo / "check.py").write_text(
        f"import subprocess\nsubprocess.run({step!r})\n{BROKEN}", encoding="utf-8"
    )
    ok(repo, "run", "--as", "before", "--count", "1", "--", *CHECK)
    saved = record(repo)
    expect_equal((len(saved["hypotheses"]), len(saved["runs"])), (1, 1))


def test_a_base_that_is_not_a_commit_id_is_refused(repo: Path) -> None:
    start(repo)
    (repo / RECORD).write_text(json.dumps(record(repo) | {"base": "HEAD"}), encoding="utf-8")
    done = call(repo, "run", "--as", "before", "--", *CHECK)
    expect_equal(done.returncode, USAGE)
    expect_in("is not a debug record", done.stderr)


def test_a_new_file_outside_a_sparse_checkout_does_not_block_a_run(repo: Path) -> None:
    git(repo, "sparse-checkout", "set", "in")
    (repo / "out").mkdir()
    (repo / "out" / "new.txt").write_text("x\n", encoding="utf-8")
    green(repo)
    expect_in("VERDICT: PROVEN", call(repo, "check", "--gate", "done").stdout)


def test_strict_line_end_settings_do_not_block_a_run(repo: Path) -> None:
    git(repo, "config", "core.autocrlf", "true")
    git(repo, "config", "core.safecrlf", "true")
    (repo / "new.txt").write_bytes(b"one\ntwo\n")
    green(repo)
    expect_in("VERDICT: PROVEN", call(repo, "check", "--gate", "done").stdout)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows allows no colon in a name")
def test_a_colon_in_the_repository_path_does_not_block_a_run(repo: Path) -> None:
    moved = repo.rename(repo.with_name("co:lon"))
    green(moved)
    expect_in("VERDICT: PROVEN", call(moved, "check", "--gate", "done").stdout)
