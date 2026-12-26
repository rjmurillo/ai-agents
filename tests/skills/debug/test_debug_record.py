"""The debug record script: the exit codes and refusals that SKILL.md promises.

Each test drives the real CLI in a real git repository. A gate that accepts
typed claims in place of runs would fail here.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "src" / "claude" / "skills" / "debug" / "scripts" / "debug_record.py"
SIGNATURE = "BOOM"
CHECK = [sys.executable, "check.py"]
BROKEN = "print('BOOM')\nraise SystemExit(1)\n"
FIXED = "print('ok')\n"

OK, EVIDENCE, USAGE = 0, 1, 2


def _git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=repo,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=True,
        timeout=60,
    )
    return done.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    (root / "check.py").write_text(BROKEN, encoding="utf-8")
    (root / ".gitignore").write_text(".project-toolkit/\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.name", "Test")
    _git(root, "config", "user.email", "test@example.invalid")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "seed")
    return root


def call(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=120,
    )


def ok(repo: Path, *args: str) -> str:
    done = call(repo, *args)
    assert done.returncode == OK, done.stdout + done.stderr
    return done.stdout


def record(repo: Path) -> dict:
    path = repo / ".project-toolkit" / "scratch" / "debug" / "record.json"
    return json.loads(path.read_text(encoding="utf-8"))


def start(repo: Path, signature: str = SIGNATURE) -> None:
    ok(repo, "start", "--expected", "ok", "--actual", "boom", "--signature", signature)


def prove_cause(repo: Path) -> None:
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "prints BOOM", "--if-false", "prints ok")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    run_id = record(repo)["runs"][-1]["id"]
    ok(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", run_id)
    ok(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", "check.py:1")


def fix(repo: Path) -> None:
    ok(repo, "fix", "--change", "print ok", "--test", "check.py")
    (repo / "check.py").write_text(FIXED, encoding="utf-8")


def test_a_red_then_green_run_of_the_same_command_is_proven(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    assert "VERDICT: PROVEN" in ok(repo, "check", "--gate", "cause")
    fix(repo)
    ok(repo, "run", "--as", "after", "--", *CHECK)
    assert "VERDICT: PROVEN" in ok(repo, "check", "--gate", "done")


def test_before_run_without_the_symptom_is_not_a_reproduction(repo: Path) -> None:
    start(repo, signature="OTHER")
    done = call(repo, "run", "--as", "before", "--", *CHECK)
    assert done.returncode == EVIDENCE
    assert "not a reproduction" in done.stdout


def test_a_different_failure_does_not_count_as_the_symptom(repo: Path) -> None:
    start(repo)
    done = call(repo, "run", "--as", "before", "--", sys.executable, "-c", "import nope_missing")
    assert done.returncode == EVIDENCE
    assert "not a reproduction" in done.stdout


def test_fix_is_refused_before_the_cause_is_proven(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    done = call(repo, "fix", "--change", "guess", "--no-test", "none")
    assert done.returncode == EVIDENCE
    assert "no root cause is recorded" in done.stdout
    assert record(repo)["fix"] is None


def test_one_red_run_does_not_show_the_failure_rate(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--count", "1", "--", *CHECK)
    prove = call(repo, "check", "--gate", "cause")
    assert prove.returncode == EVIDENCE
    assert "at least 3 times" in prove.stdout


def test_an_experiment_that_ran_before_its_prediction_is_refused(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    assert done.returncode == EVIDENCE
    assert "tests no prediction" in done.stdout
    assert record(repo)["hypotheses"][0]["verdict"] == "open"


def test_a_reproduction_cannot_stand_in_for_an_experiment(repo: Path) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "before", "--", *CHECK)
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    assert done.returncode == USAGE


def test_a_hypothesis_no_result_can_refute_is_refused(repo: Path) -> None:
    start(repo)
    done = call(repo, "hypothesis", "--claim", "c", "--if-true", "Fails", "--if-false", "fails ")
    assert done.returncode == USAGE


def test_a_refuted_hypothesis_cannot_carry_the_cause(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "resolve", "--id", "H1", "--verdict", "refuted", "--run", "R2")
    done = call(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", "check.py:1")
    assert done.returncode == EVIDENCE
    assert "no experiment confirmed" in done.stdout


@pytest.mark.parametrize(
    "citation",
    ["check.py:99", "check.py:0", "missing.py:1", "I am sure", "commit:deadbeef", "commit:main"],
)
def test_evidence_must_point_at_something_that_exists(repo: Path, citation: str) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    done = call(repo, "cause", "--claim", "c", "--hypothesis", "H1", "--evidence", citation)
    assert done.returncode == USAGE


def test_a_real_commit_and_a_recorded_run_are_evidence(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    sha = _git(repo, "rev-parse", "HEAD")
    ok(
        repo, "cause", "--claim", "c", "--hypothesis", "H1",
        "--evidence", f"commit:{sha}", "run:R1",
    )  # fmt: skip
    assert record(repo)["cause"]["evidence"] == [f"commit:{sha}", "run:R1"]


def test_after_run_that_is_still_red_exits_1(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    ok(repo, "fix", "--change", "nothing", "--no-test", "none")
    assert call(repo, "run", "--as", "after", "--", *CHECK).returncode == EVIDENCE
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == EVIDENCE
    assert "still shows" in done.stdout


def test_a_different_command_cannot_verify_the_fix(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    fix(repo)
    ok(repo, "run", "--as", "after", "--", sys.executable, "-c", "print('ok')")
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == EVIDENCE
    assert "same command" in done.stdout


def test_a_new_kind_of_failure_after_the_fix_is_not_green(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    ok(repo, "fix", "--change", "break it another way", "--no-test", "none")
    (repo / "check.py").write_text("raise SystemExit(3)\n", encoding="utf-8")
    assert call(repo, "run", "--as", "after", "--", *CHECK).returncode == EVIDENCE
    assert "does not exit 0" in call(repo, "check", "--gate", "done").stdout


def test_green_without_a_change_is_a_gap_unless_the_fix_is_outside_the_tree(repo: Path) -> None:
    flag = repo.parent / "flag"
    flag.write_text("x", encoding="utf-8")
    probe = (
        f"import os,sys; b=os.path.exists({str(flag)!r}); print('BOOM' if b else 'ok'); sys.exit(b)"
    )
    command = [sys.executable, "-c", probe]
    start(repo)
    ok(repo, "run", "--as", "before", "--", *command)
    prove_cause(repo)
    ok(repo, "fix", "--change", "remove flag", "--no-test", "config")
    flag.unlink()
    ok(repo, "run", "--as", "after", "--", *command)
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == EVIDENCE
    assert "no file changed" in done.stdout
    ok(repo, "fix", "--change", "remove flag", "--no-test", "config", "--outside-tree", "a flag")
    ok(repo, "run", "--as", "after", "--", *command)
    # Nothing shows that the flag, and not chance, turned the check green.
    assert "VERDICT: ATTESTED" in ok(repo, "check", "--gate", "done")


def test_a_typed_observation_is_attested_and_never_proven(repo: Path) -> None:
    start(repo)
    ok(
        repo, "observe", "--as", "before", "--source", "dashboard",
        "--saw", "500s", "--symptom", "present",
    )  # fmt: skip
    prove_cause(repo)
    out = ok(repo, "check", "--gate", "cause")
    assert "VERDICT: ATTESTED" in out
    assert "PROVEN" not in out


def test_a_hang_is_a_symptom_and_leaves_no_child_behind(repo: Path) -> None:
    marker = repo.parent / "child-lived"
    child = f"import time; time.sleep(3); open({str(marker)!r}, 'w').close()"
    parent = (
        "import subprocess,sys,time;"
        f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(60)"
    )
    ok(repo, "start", "--expected", "ends", "--actual", "hangs", "--hang")
    out = ok(
        repo, "run", "--as", "before", "--count", "1", "--timeout", "1",
        "--", sys.executable, "-c", parent,
    )  # fmt: skip
    assert "SYMPTOM: 1 of 1 runs" in out
    if sys.platform != "win32":
        time.sleep(3)
        assert not marker.exists()


def test_flags_after_the_separator_belong_to_the_command(repo: Path) -> None:
    start(repo)
    probe = "import sys; print('BOOM', sys.argv[1:])"
    out = ok(repo, "run", "--as", "before", "--", sys.executable, "-c", probe, "--", "--count", "9")
    assert "['--', '--count', '9']" in out
    assert record(repo)["runs"][0]["count"] == 3


@pytest.mark.parametrize("signature", ["(", "x*"])
def test_a_signature_that_cannot_identify_the_symptom_is_refused(
    repo: Path, signature: str
) -> None:
    done = call(repo, "start", "--expected", "a", "--actual", "b", "--signature", signature)
    assert done.returncode == USAGE


def test_start_never_overwrites_a_record(repo: Path) -> None:
    start(repo)
    done = call(repo, "start", "--expected", "x", "--actual", "y", "--hang")
    assert done.returncode == USAGE
    assert record(repo)["symptom"]["expected"] == "ok"


@pytest.mark.parametrize(
    "content",
    [
        "not json",
        "[]",
        "{}",
        '{"symptom": {}, "runs": null, "hypotheses": [], "cause": null, "fix": null,'
        ' "ignored": [], "seq": 0}',
    ],
)
def test_an_unreadable_record_exits_2(repo: Path, content: str) -> None:
    path = repo.parent / "bad.json"
    path.write_text(content, encoding="utf-8")
    done = call(repo, "check", "--gate", "cause", "--record", str(path))
    assert done.returncode == USAGE


def test_missing_record_and_missing_command_exit_2(repo: Path) -> None:
    assert call(repo, "check", "--gate", "cause").returncode == USAGE
    start(repo)
    assert call(repo, "run", "--as", "before").returncode == USAGE
    assert call(repo, "run", "--as", "before", "--", "no-such-program-x").returncode == USAGE
    assert record(repo)["runs"] == []


def test_it_works_outside_a_git_repository(tmp_path: Path) -> None:
    (tmp_path / "check.py").write_text(BROKEN, encoding="utf-8")
    env_probe = subprocess.run(
        ["git", "rev-parse", "--git-dir"],
        cwd=tmp_path,
        capture_output=True,
        check=False,
        timeout=60,
    )
    if env_probe.returncode == 0:
        pytest.skip("the temporary directory sits inside a git repository")
    start(tmp_path)
    ok(tmp_path, "run", "--as", "before", "--", *CHECK)
    prove_cause(tmp_path)
    fix(tmp_path)
    ok(tmp_path, "run", "--as", "after", "--", *CHECK)
    # Without git, no snapshot shows that the code changed.
    assert "VERDICT: ATTESTED" in ok(tmp_path, "check", "--gate", "done")


def green(repo: Path) -> None:
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    fix(repo)
    ok(repo, "run", "--as", "after", "--", *CHECK)


def test_reverting_the_fix_after_the_green_run_reopens_the_gate(repo: Path) -> None:
    green(repo)
    (repo / "check.py").write_text(BROKEN, encoding="utf-8")
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == EVIDENCE
    assert "changed after the last green run" in done.stdout


def test_a_commit_of_the_verified_code_keeps_the_verdict(repo: Path) -> None:
    green(repo)
    _git(repo, "commit", "-aqm", "fix")
    assert "VERDICT: PROVEN" in ok(repo, "check", "--gate", "done")


def test_the_script_leaves_the_index_and_objects_alone(repo: Path) -> None:
    (repo / "new.py").write_text("x = 1\n", encoding="utf-8")
    before = (_git(repo, "status", "--porcelain"), _git(repo, "count-objects"))
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    assert (_git(repo, "status", "--porcelain"), _git(repo, "count-objects")) == before


def test_a_log_that_the_check_writes_is_not_a_code_change(repo: Path) -> None:
    noisy = "import sys,time; open('app.log','a').write(str(time.time_ns())); "
    (repo / "check.py").write_text(noisy + BROKEN, encoding="utf-8")
    _git(repo, "commit", "-aqm", "noisy")
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    ok(repo, "fix", "--change", "none", "--no-test", "none")
    call(repo, "run", "--as", "after", "--", *CHECK)
    assert "no file changed" in call(repo, "check", "--gate", "done").stdout
    (repo / "check.py").write_text(noisy + FIXED, encoding="utf-8")
    ok(repo, "run", "--as", "after", "--", *CHECK)
    assert "VERDICT: PROVEN" in ok(repo, "check", "--gate", "done")


def test_a_judged_hypothesis_cannot_be_judged_again(repo: Path) -> None:
    start(repo)
    ok(repo, "hypothesis", "--claim", "c", "--if-true", "a", "--if-false", "b")
    ok(repo, "run", "--as", "experiment", "--count", "1", "--", *CHECK)
    ok(repo, "resolve", "--id", "H1", "--verdict", "refuted", "--run", "R1")
    done = call(repo, "resolve", "--id", "H1", "--verdict", "confirmed", "--run", "R1")
    assert done.returncode == USAGE
    assert record(repo)["hypotheses"][0]["verdict"] == "refuted"


def test_text_comes_from_a_file_with_an_at_sign(repo: Path) -> None:
    text = "can't $(touch pwned) `x`"
    (repo.parent / "actual.txt").write_text(text + "\n", encoding="utf-8")
    ok(repo, "start", "--expected", "ok", "--actual", "@../actual.txt", "--hang")
    assert record(repo)["symptom"]["actual"] == text
    done = call(repo, "hypothesis", "--claim", "@../no", "--if-true", "a", "--if-false", "b")
    assert done.returncode == USAGE


def test_crlf_output_matches_a_line_end(repo: Path) -> None:
    start(repo, signature="BOOM$")
    probe = "import sys; sys.stdout.buffer.write(b'BOOM\\r\\nend')"
    ok(repo, "run", "--as", "before", "--", sys.executable, "-c", probe)
    assert record(repo)["runs"][0]["hits"] == 3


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
    assert call(folder, "fix", "--change", "c", "--test", ".").returncode == USAGE
    ok(folder, "fix", "--change", "c", "--test", "test_mod.py::test_x")


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
def test_a_terminated_script_takes_its_command_with_it(repo: Path) -> None:
    start(repo)
    marker = repo.parent / "lived"
    up = repo.parent / "up"
    probe = f"import time; open({str(up)!r},'w'); time.sleep(3); open({str(marker)!r},'w')"
    process = subprocess.Popen(
        [sys.executable, str(SCRIPT), "run", "--as", "before", "--", sys.executable, "-c", probe],
        cwd=repo,
    )
    for _ in range(300):
        if up.exists():
            break
        time.sleep(0.1)
    assert up.exists()
    process.terminate()
    assert process.wait(timeout=30) != 0
    time.sleep(3)
    assert not marker.exists()


def test_the_artifact_root_override_moves_the_default_record(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_AGENTS_ARTIFACT_ROOT", str(tmp_path / "artifacts"))
    start(repo)
    assert (tmp_path / "artifacts" / "scratch" / "debug" / "record.json").is_file()
    assert not (repo / ".project-toolkit").exists()


def test_a_file_only_the_green_run_writes_is_not_a_fix(repo: Path) -> None:
    flag = repo.parent / "flag"
    flag.write_text("x", encoding="utf-8")
    (repo / "ok.stamp").write_text("old", encoding="utf-8")
    (repo / "check.py").write_text(
        f"import os,time\nif os.path.exists({str(flag)!r}):\n    print('BOOM')\n"
        "    raise SystemExit(1)\nopen('ok.stamp','w').write(str(time.time_ns()))\n",
        encoding="utf-8",
    )
    start(repo)
    ok(repo, "run", "--as", "before", "--", *CHECK)
    prove_cause(repo)
    ok(repo, "fix", "--change", "nothing", "--no-test", "none")
    flag.unlink()
    assert "NOT_COUNTED: ok.stamp" in ok(repo, "run", "--as", "after", "--", *CHECK)
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == EVIDENCE
    assert "no file changed" in done.stdout


def test_a_git_failure_is_an_error_and_not_a_weaker_check(repo: Path) -> None:
    green(repo)
    path = repo / ".project-toolkit" / "scratch" / "debug" / "record.json"
    path.write_text(json.dumps(record(repo) | {"base": "0" * 40}), encoding="utf-8")
    done = call(repo, "check", "--gate", "done")
    assert done.returncode == USAGE
    assert "git diff-index failed" in done.stderr


def test_a_repository_without_a_commit_still_compares_code(repo: Path) -> None:
    fresh = repo.parent / "fresh"
    fresh.mkdir()
    _git(fresh, "init", "-q")
    (fresh / "check.py").write_text(BROKEN, encoding="utf-8")
    green(fresh)
    assert "VERDICT: PROVEN" in ok(fresh, "check", "--gate", "done")


def test_the_default_record_stays_out_of_git_status(repo: Path) -> None:
    (repo / ".gitignore").unlink()
    _git(repo, "commit", "-aqm", "no ignore file")
    start(repo)
    assert _git(repo, "status", "--porcelain") == ""


def test_an_experiment_on_a_scratch_copy_uses_the_first_record(repo: Path) -> None:
    start(repo)
    path = repo / ".project-toolkit" / "scratch" / "debug" / "record.json"
    copy = repo.parent / "copy"
    copy.mkdir()
    (copy / "check.py").write_text(FIXED, encoding="utf-8")
    ok(copy, "run", "--as", "experiment", "--record", str(path), "--", *CHECK)
    assert record(repo)["runs"][0]["hits"] == 0
