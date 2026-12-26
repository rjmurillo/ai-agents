"""The debug record script: the exit codes and refusals that SKILL.md promises.

Each test drives the real CLI in a real git repository. A gate that accepts
typed claims in place of runs would fail here.
"""

from __future__ import annotations

import asyncio
import json
import signal
import sys
import time
from typing import TYPE_CHECKING

import pytest

from tests.lib.expectations import expect, expect_equal
from tests.skills.debug.support import (
    CHECK,
    EVIDENCE,
    OK,
    SCRIPT,
    SIGNATURE,
    USAGE,
    call,
    expect_in,
    fix,
    git,
    ok,
    prove_cause,
    record,
    reproduced,
    start,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_a_red_then_green_run_of_the_same_command_is_proven(repo: Path) -> None:
    reproduced(repo)
    expect_in("VERDICT: PROVEN", ok(repo, "check", "--gate", "cause"))
    fix(repo)
    ok(repo, "run", "--as", "after", "--", *CHECK)
    expect_in("VERDICT: PROVEN", ok(repo, "check", "--gate", "done"))


def test_before_run_without_the_symptom_is_not_a_reproduction(repo: Path) -> None:
    start(repo, signature="OTHER")
    done = call(repo, "run", "--as", "before", "--", *CHECK)
    expect_equal(done.returncode, EVIDENCE)
    expect_in("not a reproduction", done.stdout)


def test_a_different_failure_does_not_count_as_the_symptom(repo: Path) -> None:
    start(repo)
    done = call(repo, "run", "--as", "before", "--", sys.executable, "-c", "import nope_missing")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("not a reproduction", done.stdout)


def test_fix_is_refused_before_the_cause_is_proven(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    done = call(repo, "fix", "--change", "guess", "--no-test", "none")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("no root cause is recorded", done.stdout)
    expect_equal(record(repo)["fix"], None)


def test_one_red_run_does_not_show_the_failure_rate(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--count", "1", "--", *CHECK)
    prove = call(repo, "check", "--gate", "cause")
    expect_equal(prove.returncode, EVIDENCE)
    expect_in("at least 3 times", prove.stdout)


def test_an_experiment_that_ran_before_its_prediction_is_refused(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("tests no prediction", done.stdout)
    expect_equal(record(repo)["hypotheses"][0]["verdict"], "open")


def test_a_reproduction_cannot_stand_in_for_an_experiment(repo: Path) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "before", "--", *CHECK)
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    expect_equal(done.returncode, USAGE)


def test_a_hypothesis_no_result_can_refute_is_refused(repo: Path) -> None:
    start(repo)
    done = call(repo, "hypothesis", "--claim", "c", "--if-true", "Fails", "--if-false", "fails ")
    expect_equal(done.returncode, USAGE)


def test_a_refuted_hypothesis_cannot_carry_the_cause(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "resolve", "--id", "H1", "--verdict", "refuted", "--run", "R2")
    done = call(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", "check.py:1")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("no experiment confirmed", done.stdout)


@pytest.mark.parametrize(
    "citation",
    ["check.py:99", "check.py:0", "missing.py:1", "I am sure", "commit:deadbeef", "commit:main"],
)
def test_evidence_must_point_at_something_that_exists(repo: Path, citation: str) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    done = call(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", citation)
    expect_equal(done.returncode, USAGE)


def test_a_real_commit_and_a_recorded_run_are_evidence(repo: Path) -> None:
    reproduced(repo)
    sha = git(repo, "rev-parse", "HEAD")
    ok(
        repo, "cause", "--claim", "c", "--hypothesis", "H1",
        "--evidence", f"commit:{sha}", "run:R1",
    )  # fmt: skip
    expect_equal(record(repo)["cause"]["evidence"], [f"commit:{sha}", "run:R1"])


def test_after_run_that_is_still_red_exits_1(repo: Path) -> None:
    reproduced(repo)
    ok(repo, "fix", "--change", "nothing", "--no-test", "none")
    expect_equal(call(repo, "run", "--as", "after", "--", *CHECK).returncode, EVIDENCE)
    done = call(repo, "check", "--gate", "done")
    expect_equal(done.returncode, EVIDENCE)
    expect_in("still shows", done.stdout)


def test_a_typed_observation_is_attested_and_never_proven(repo: Path) -> None:
    start(repo)
    ok(
        repo, "observe", "--as", "before", "--source", "dashboard",
        "--saw", "500s", "--symptom", "present",
    )  # fmt: skip
    prove_cause(repo)
    out = ok(repo, "check", "--gate", "cause")
    expect_in("VERDICT: ATTESTED", out)
    expect("PROVEN" not in out, out)


def test_a_hang_is_a_symptom_and_leaves_no_child_behind(repo: Path) -> None:
    marker = repo.parent / "child-lived"
    child = f"import time; time.sleep(3); open({marker.as_posix()!r}, 'w').close()"
    parent = (
        "import subprocess,sys,time;"
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"
    )
    ok(repo, "start", "--expected", "ends", "--actual", "hangs", "--hang")
    out = ok(
        repo, "run", "--as", "before", "--count", "1", "--timeout", "1",
        "--", sys.executable, "-c", parent,
    )  # fmt: skip
    expect_in("SYMPTOM: 1 of 1 runs", out)
    if sys.platform != "win32":
        time.sleep(3)
        expect(not marker.exists(), "the command outlived the script")


def test_flags_after_the_separator_belong_to_the_command(repo: Path) -> None:
    start(repo)
    probe = "import sys; print('BOOM', sys.argv[1:])"
    out = ok(repo, "run", "--as", "before", "--", sys.executable, "-c", probe, "--", "--count", "9")
    expect_in("['--', '--count', '9']", out)
    expect_equal(record(repo)["runs"][0]["count"], 3)


@pytest.mark.parametrize("signature", ["(", "x*"])
def test_a_signature_that_cannot_identify_the_symptom_is_refused(
    repo: Path, signature: str
) -> None:
    done = call(repo, "start", "--expected", "a", "--actual", "b", "--signature", signature)
    expect_equal(done.returncode, USAGE)


def test_start_never_overwrites_a_record(repo: Path) -> None:
    start(repo)
    done = call(repo, "start", "--expected", "x", "--actual", "y", "--hang")
    expect_equal(done.returncode, USAGE)
    expect_equal(record(repo)["symptom"]["expected"], "ok")


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        "{}",
        json.dumps(dict.fromkeys(("symptom", "runs", "hypotheses", "cause", "fix", "ignored"))),
    ],
)
def test_an_unreadable_record_exits_2(repo: Path, content: str) -> None:
    path = repo.parent / "bad.json"
    path.write_text(content, encoding="utf-8")
    done = call(repo, "check", "--gate", "cause", "--record", str(path))
    expect_equal(done.returncode, USAGE)


def test_missing_record_and_missing_command_exit_2(repo: Path) -> None:
    expect_equal(call(repo, "check", "--gate", "cause").returncode, USAGE)
    start(repo)
    expect_equal(call(repo, "run", "--as", "before").returncode, USAGE)
    expect_equal(call(repo, "run", "--as", "before", "--", "no-such-program-x").returncode, USAGE)
    expect_equal(record(repo)["runs"], [])


def test_a_judged_hypothesis_cannot_be_judged_again(repo: Path) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "resolve", "--id", "H1", "--verdict", "refuted", "--run", "R1")
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    expect_equal(done.returncode, USAGE)
    expect_equal(record(repo)["hypotheses"][0]["verdict"], "refuted")


def test_text_comes_from_a_file_with_an_at_sign(repo: Path) -> None:
    text = "can't $(touch pwned) `x`"
    (repo.parent / "actual.txt").write_text(text + "\n", encoding="utf-8")
    ok(repo, "start", "--expected", "ok", "--actual", "@../actual.txt", "--hang")
    expect_equal(record(repo)["symptom"]["actual"], text)
    done = call(repo, "hypothesis", "--claim", "@../no", "--if-true", "a", "--if-false", "b")
    expect_equal(done.returncode, USAGE)


def test_crlf_output_matches_a_line_end(repo: Path) -> None:
    start(repo, signature="BOOM$")
    probe = "import sys; sys.stdout.buffer.write(b'BOOM\\r\\nend')"
    ok(repo, "run", "--as", "before", "--", sys.executable, "-c", probe)
    expect_equal(record(repo)["runs"][0]["hits"], 3)


def test_paths_resolve_from_the_current_folder(repo: Path) -> None:
    folder = repo / "pkg"
    folder.mkdir()
    (folder / "test_mod.py").write_text("x = 1\n", encoding="utf-8")
    ok(folder, "start", "--expected", "ok", "--actual", "boom", "--signature", SIGNATURE)
    ok(folder, "run", "--as", "before", "--", sys.executable, "../check.py")
    ok(folder, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(folder, "run", "--as", "experiment", "--count", "1", "--", sys.executable, "../check.py")
    ok(folder, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R2")
    ok(folder, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", "test_mod.py:1")
    expect_equal(call(folder, "fix", "--change", "c", "--test", ".").returncode, USAGE)
    ok(folder, "fix", "--change", "c", "--test", "test_mod.py::test_x")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
@pytest.mark.parametrize("stop", ["SIGTERM", "SIGHUP", "SIGINT"])
def test_a_stopped_script_takes_its_command_with_it(repo: Path, stop: str) -> None:
    start(repo)
    marker = repo.parent / "lived"
    up = repo.parent / "up"
    slow = f"time.sleep(3); open({marker.as_posix()!r},'w')"
    probe = f"import time; open({up.as_posix()!r},'w'); {slow}"
    argv = [sys.executable, str(SCRIPT), "run", "--as", "before", "--"]

    async def terminate_when_up() -> int:
        script = await asyncio.create_subprocess_exec(*argv, sys.executable, "-c", probe, cwd=repo)
        for _ in range(300):
            if up.exists():
                break
            await asyncio.sleep(0.1)
        script.send_signal(getattr(signal, stop))
        return await script.wait()

    code = asyncio.run(terminate_when_up())
    expect(up.exists(), "the command never started")
    expect(code != OK, "the script reported success")
    time.sleep(3)
    expect(not marker.exists(), "the command outlived the script")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_an_ignored_hangup_stays_ignored(repo: Path) -> None:
    start(repo)
    up = repo.parent / "up"
    probe = f"import time; open({up.as_posix()!r},'w'); time.sleep(1); print('KeyError: x')"
    words = [sys.executable, str(SCRIPT), "run", "--as", "after", "--", sys.executable, "-c", probe]

    async def hang_up() -> int:
        script = await asyncio.create_subprocess_exec("nohup", *words, cwd=repo)
        for _ in range(300):
            if up.exists():
                break
            await asyncio.sleep(0.1)
        script.send_signal(signal.SIGHUP)
        return await script.wait()

    code = asyncio.run(hang_up())
    expect(up.exists(), "the command never started")
    expect(code in {OK, EVIDENCE}, f"the hangup ended the script: {code}")


def test_the_artifact_root_override_moves_the_default_record(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_AGENTS_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    start(repo)
    expect(
        (tmp_path / "artifacts" / "scratch" / "debug" / "record.json").is_file(),
        "no record there",
    )
    expect(
        not (repo / ".project-toolkit").exists(),
        "it wrote to the repository",
    )


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")
def test_a_read_only_folder_names_the_way_out(repo: Path) -> None:
    repo.chmod(0o555)
    try:
        done = call(repo, "start", "--expected", "a", "--actual", "b", "--hang")
    finally:
        repo.chmod(0o755)
    if done.returncode == OK:
        pytest.skip("this user can write anywhere")
    expect_equal(done.returncode, USAGE)
    expect_in("pass --record PATH", done.stderr)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")
def test_a_child_that_outlives_its_command_is_stopped(repo: Path) -> None:
    start(repo)
    marker = repo.parent / "lived"
    left = f"(sleep 2; touch '{marker}') >/dev/null 2>&1 & echo BOOM"
    ok(repo, "run", "--as", "before", "--count", "1", "--", "sh", "-c", left)
    time.sleep(3)
    expect(not marker.exists(), "a child of the command lived on")


def test_the_output_of_a_later_failure_is_kept(repo: Path) -> None:
    start(repo)
    seen = repo.parent / "seen"
    probe = f"import os,sys; b=os.path.exists({seen.as_posix()!r}); "
    probe += f"open({seen.as_posix()!r},'w'); print('disk full' if b else 'fine'); sys.exit(7*b)"
    call(repo, "run", "--as", "after", "--", sys.executable, "-c", probe)
    expect_in("disk full", record(repo)["runs"][-1]["tail"])


def test_the_gates_name_a_missing_reproduction_and_a_missing_fix(repo: Path) -> None:
    start(repo)
    missing = call(repo, "check", "--gate", "cause")
    expect_equal(missing.returncode, EVIDENCE)
    expect_in("no `before` run showed the symptom", missing.stdout)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    unfixed = call(repo, "check", "--gate", "done")
    expect_equal(unfixed.returncode, EVIDENCE)
    expect_in("no fix is recorded", unfixed.stdout)


def test_start_says_why_git_finds_no_repository(tmp_path: Path) -> None:
    place = ("--record", str(tmp_path / "r.json"))
    words = ("--expected", "ok", "--actual", "boom", "--signature", "BOOM")
    expect_in(
        "NO_GIT: the verdict can be ATTESTED at most, because git rev-parse failed",
        ok(tmp_path, "start", *place, *words),
    )
