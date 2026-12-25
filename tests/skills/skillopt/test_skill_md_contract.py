"""Bind the skillopt SKILL.md contract to the shipped scripts.

The SKILL.md documents triggers, script paths, exit codes, and verdict names.
These tests read the rendered SKILL.md from every shipped root and run the
bundled scripts from an unrelated working directory, so prose drift goes red.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
_BUILD_SCRIPTS = REPO_ROOT / "build" / "scripts"
sys.path.insert(0, str(_BUILD_SCRIPTS))
try:
    import plugin_run_launcher
finally:
    sys.path.remove(str(_BUILD_SCRIPTS))

SKILL_REL = Path("skills") / "skillopt"
SHIPPED_ROOTS = (".claude", "src/claude", "src/copilot-cli", "src/codex")
BODY_ROOTS = (*SHIPPED_ROOTS, "src/cursor", "src/hermes/project-toolkit-authoring")
TRIGGERS = (
    "optimize this skill",
    "make this skill better",
    "compress these skills safely",
    "tune this prompt against an eval",
)
VERDICTS = (
    "ACCEPT_PARETO",
    "REJECT",
    "REJECT_UNVERIFIED",
    "REJECT_NULL_CONTROL",
    "REJECT_CEILING",
)
BUNDLED = (
    "scripts/skillopt.py",
    "scripts/mine_sessions.py",
    "scripts/_skillopt_patching.py",
    "scripts/_skillopt_gates.py",
    "scripts/_skillopt_buffer.py",
    "scripts/_skillopt_bundle.py",
    "scripts/_skillopt_runner.py",
    "scripts/_mine_records.py",
    "scripts/_mine_handoff.py",
    "scripts/_mine_sources.py",
    "references/eval-set-format.md",
    "references/slow-section-convention.md",
    "references/mechanism.md",
    "references/anti-patterns.md",
    "references/windows-powershell-setup.md",
    "references/cross-machine-mining.md",
    "references/example-eval.json",
    "references/example-incumbent-results.json",
    "references/example-candidate-results.json",
)
EXCLUDED = ("scripts/mine.sh", "baselines", "pilots", "references/candidate-review.md")


def _skill_dir(root: str) -> Path:
    return REPO_ROOT / root / SKILL_REL


def _skill_md(root: str = ".claude") -> str:
    return (_skill_dir(root) / "SKILL.md").read_text(encoding="utf-8")


def _run(script: str, *args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    path = _skill_dir(".claude") / "scripts" / script
    return subprocess.run(
        [sys.executable, str(path), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _write_json(path: Path, data: object) -> str:
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_install_exposes_triggers_and_tooling(root: str) -> None:
    skill_dir = _skill_dir(root)
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert text.startswith("---\nname: skillopt\n")
    for trigger in TRIGGERS:
        assert trigger in text
    for rel in BUNDLED:
        assert (skill_dir / rel).is_file(), rel
    for rel in EXCLUDED:
        assert not (skill_dir / rel).exists(), rel


def test_every_plugin_root_install_is_a_shipped_root(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts" / "validation"))
    from check_plugin_frontmatter_self_containment import plugin_roots

    installed = {root for root in plugin_roots(REPO_ROOT) if _skill_dir(root).is_dir()}
    assert installed, "no plugin root ships skillopt"
    assert installed - set(SHIPPED_ROOTS) == set()


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_shipped_copies_are_byte_identical(root: str) -> None:
    for rel in BUNDLED:
        source = (_skill_dir(".claude") / rel).read_bytes()
        assert (_skill_dir(root) / rel).read_bytes() == source, rel


def test_skill_md_documents_every_verdict_and_boundary() -> None:
    text = _skill_md()
    for verdict in VERDICTS:
        assert verdict in text
    for term in ("ACCEPTED_NOT_DEPLOYED", "skillforge", "context-optimizer", "py -3"):
        assert term in text
    assert "~/Documents" not in text
    assert "SOUL.md" not in text


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_skill_md_budget_step_documents_zero_based_indexing(root: str) -> None:
    text = " ".join(_skill_md(root).split())
    assert "`skillopt.py budget --step T --total N`" in text
    assert "T is 0-based, from 0 to N-1" in text


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_ceiling_guidance_forbids_regating_the_same_candidate(root: str) -> None:
    skill_dir = _skill_dir(root)
    for rel in ("SKILL.md", "references/eval-set-format.md"):
        text = " ".join((skill_dir / rel).read_text(encoding="utf-8").split())
        assert "Never re-gate this candidate on tasks written after it" in text, rel
        assert "author a fresh candidate" in text, rel
        assert "REJECT_CEILING" in text, rel


def test_skill_md_invocations_use_plugin_root_python3() -> None:
    calls = {
        (match.script_rel, match.args)
        for line in _skill_md().splitlines()
        for match in plugin_run_launcher.find_locators(line)
        if match.script_rel
    }
    assert ("skills/skillopt/scripts/skillopt.py", "--help") in calls
    assert ("skills/skillopt/scripts/mine_sessions.py", "--help") in calls
    assert ("skills/skillopt/scripts/skillopt.py", "where") in calls


def test_documented_help_runs_from_unrelated_directory(tmp_path: Path) -> None:
    for script in ("skillopt.py", "mine_sessions.py"):
        result = _run(script, "--help", cwd=tmp_path)
        assert result.returncode == 0, result.stderr


def test_worked_example_accepts_from_its_directory() -> None:
    refs = _skill_dir(".claude") / "references"
    result = _run(
        "skillopt.py",
        "pair-gate",
        "--eval",
        "example-eval.json",
        "--incumbent-results",
        "example-incumbent-results.json",
        "--candidate-results",
        "example-candidate-results.json",
        cwd=refs,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["verdict"] == "ACCEPT_PARETO"
    assert report["gains"] == ["t8"]
    assert report["regressions"] == []


def test_documented_exit_codes_for_pair_gate(tmp_path: Path) -> None:
    eval_path = _write_json(tmp_path / "eval.json", {"splits": {"sel": ["a", "b"]}})
    incumbent = _write_json(tmp_path / "inc.json", {"a": True, "b": False})
    regress = _write_json(tmp_path / "reg.json", {"a": False, "b": True})
    unverified = _write_json(tmp_path / "unv.json", {"a": True, "b": "UNVERIFIED"})
    gain = _write_json(tmp_path / "gain.json", {"a": True, "b": True})
    null = _write_json(tmp_path / "null.json", {"a": True, "b": True})

    def gate(candidate: str, *extra: str) -> tuple[int, str]:
        result = _run(
            "skillopt.py",
            "pair-gate",
            "--eval",
            eval_path,
            "--incumbent-results",
            incumbent,
            "--candidate-results",
            candidate,
            *extra,
            cwd=tmp_path,
        )
        verdict = json.loads(result.stdout)["verdict"] if result.stdout else ""
        return result.returncode, verdict

    assert gate(gain) == (0, "ACCEPT_PARETO")
    assert gate(regress) == (1, "REJECT")
    assert gate(unverified) == (1, "REJECT_UNVERIFIED")
    digest = "a" * 64
    null_args = ("--null-results", null, "--incumbent-sha256", digest, "--null-sha256", digest)
    assert gate(gain, *null_args) == (1, "REJECT_NULL_CONTROL")
    assert gate(gain, "--null-results", null)[0] == 2  # null control without hashes

    empty = _write_json(tmp_path / "empty.json", {"splits": {"sel": []}})
    result = _run(
        "skillopt.py",
        "pair-gate",
        "--eval",
        empty,
        "--incumbent-results",
        incumbent,
        "--candidate-results",
        gain,
        cwd=tmp_path,
    )
    assert result.returncode == 2


def test_documented_exit_codes_for_exposed_selection(tmp_path: Path) -> None:
    eval_path = _write_json(
        tmp_path / "eval.json", {"splits": {"sel": ["a", "b"]}, "exposed": ["b"]}
    )
    results = _write_json(tmp_path / "r.json", {"a": True, "b": True})
    result = _run(
        "skillopt.py",
        "pair-gate",
        "--eval",
        eval_path,
        "--incumbent-results",
        results,
        "--candidate-results",
        results,
        cwd=tmp_path,
    )
    assert result.returncode == 2


def test_documented_exit_codes_for_apply_and_buffer(tmp_path: Path) -> None:
    target = tmp_path / "target.md"
    target.write_bytes(b"# Skill\n\n## Rules\n")
    original = target.read_bytes()
    patches = _write_json(tmp_path / "p.json", [{"op": "append", "text": "- new rule"}])
    evals = _write_json(tmp_path / "eval.json", {"splits": {"sel": ["t1"]}})

    same = _run(
        "skillopt.py",
        "apply",
        "--eval",
        evals,
        "--skill",
        str(target),
        "--patches",
        patches,
        "--budget",
        "1",
        "--out",
        str(target),
        cwd=tmp_path,
    )
    assert same.returncode == 2
    assert target.read_bytes() == original

    over = _run(
        "skillopt.py",
        "apply",
        "--eval",
        evals,
        "--skill",
        str(target),
        "--patches",
        patches,
        "--budget",
        "0",
        "--out",
        str(tmp_path / "c.md"),
        cwd=tmp_path,
    )
    assert over.returncode == 2

    buffer = str(tmp_path / "rejected.jsonl")
    novel = _run(
        "skillopt.py", "buffer-check", "--buffer", buffer, "--patches", patches, cwd=tmp_path
    )
    assert (novel.returncode, novel.stdout.strip()) == (1, "NOVEL")
    added = _run(
        "skillopt.py",
        "buffer-add",
        "--buffer",
        buffer,
        "--patches",
        patches,
        "--score",
        "0.5",
        "--incumbent",
        "0.5",
        cwd=tmp_path,
    )
    assert added.returncode == 0
    known = _run(
        "skillopt.py", "buffer-check", "--buffer", buffer, "--patches", patches, cwd=tmp_path
    )
    assert (known.returncode, known.stdout.strip()) == (0, "KNOWN-BAD")


def test_documented_exit_codes_for_scalar_gate_and_hash(tmp_path: Path) -> None:
    accept = _run("skillopt.py", "gate", "--candidate", "0.6", "--incumbent", "0.5", cwd=tmp_path)
    tie = _run("skillopt.py", "gate", "--candidate", "0.5", "--incumbent", "0.5", cwd=tmp_path)
    assert (accept.returncode, accept.stdout.strip()) == (0, "ACCEPT")
    assert (tie.returncode, tie.stdout.strip()) == (1, "REJECT")

    target = tmp_path / "t.md"
    target.write_bytes(b"x")
    mismatch = _run("skillopt.py", "hash", str(target), "--expect", "0" * 64, cwd=tmp_path)
    assert mismatch.returncode == 1
    assert "MISMATCH" in mismatch.stdout


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_preconditions_require_two_isolated_runners(root: str) -> None:
    text = _skill_md(root)
    start = text.index("## Preconditions")
    end = text.index("## Scripts", start)
    preconditions = " ".join(text[start:end].split())
    assert "Two isolated runners" in preconditions
    assert "fresh subagent or another session" in preconditions
    assert "do not run skillopt" in preconditions
    assert "gate cannot be independent" in preconditions
    assert "same agent are still exposed" in preconditions
    assert (
        "must not write, run, or see the `sel` prompts, verifiers, or per-task results"
        in preconditions
    )


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_process_cross_reference_matches_precondition_number(root: str) -> None:
    text = _skill_md(root)
    pre_start = text.index("## Preconditions")
    pre_end = text.index("## Scripts", pre_start)
    proc_start = text.index("## Process")
    proc_end = text.index("## Before promotion", proc_start)
    assert "4. **Two isolated runners.**" in text[pre_start:pre_end]
    assert "(Precondition 4)" in text[proc_start:proc_end]


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_eval_set_format_says_who_may_write_replacement_holdouts(root: str) -> None:
    refs = _skill_dir(root) / "references" / "eval-set-format.md"
    text = " ".join(refs.read_text(encoding="utf-8").split())
    assert "Replacement holdouts must come from an author who has not seen the candidate" in text
    assert "If the candidate author also writes them, they are exposed too" in text
    assert "candidate author saw at any point in the run" in text
    assert "before the candidate was frozen" not in text


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_limits_and_checklist_cover_single_runner_harness(root: str) -> None:
    text = _skill_md(root)
    limits = " ".join(text[text.index("## Limits") : text.index("## Anti-Patterns")].split())
    assert "cannot run a separate `sel` runner must not run skillopt at all" in limits
    assert "not even to flag" in limits
    assert "Precondition 4" in limits
    checklist = " ".join(text[text.index("## Verification") : text.index("## Close-out")].split())
    assert (
        "A runner other than the candidate author wrote and ran the `sel` tasks,"
        " and the author never saw them."
    ) in checklist


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_replacement_holdout_remedy_names_who_may_write_them(root: str) -> None:
    text = _skill_md(root)
    start = text.index("## Preconditions")
    end = text.index("## Scripts", start)
    preconditions = " ".join(text[start:end].split())
    assert (
        "add untouched holdout tasks written by a runner who has not seen the candidate"
        " (Precondition 4)"
    ) in preconditions


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_precondition_four_does_not_repeat_runner_sentence(root: str) -> None:
    text = _skill_md(root)
    start = text.index("## Preconditions")
    end = text.index("## Scripts", start)
    preconditions = " ".join(text[start:end].split())
    assert preconditions.count("fresh subagent or another session") == 1


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_sel_runner_holds_full_eval_json_and_author_gets_train_only_copy(root: str) -> None:
    text = _skill_md(root)
    start = text.index("## Preconditions")
    end = text.index("## Scripts", start)
    preconditions = " ".join(text[start:end].split())
    assert "The `sel` runner writes and holds the full `eval.json`" in preconditions
    assert (
        "The author gets a train-only copy that keeps the `sel` task ids"
        " but drops the `sel` task bodies"
    ) in preconditions
    assert "`apply` reads only those ids" in preconditions
    assert "Only the gate verdict goes back" in preconditions


@pytest.mark.parametrize("root", BODY_ROOTS)
def test_sel_exposure_bound_is_the_whole_run_in_every_place(root: str) -> None:
    text = _skill_md(root)
    pre_start = text.index("## Preconditions")
    pre_end = text.index("## Scripts", pre_start)
    proc_start = text.index("## Process")
    proc_end = text.index("## Before promotion", proc_start)
    preconditions = " ".join(text[pre_start:pre_end].split())
    process = " ".join(text[proc_start:proc_end].split())
    assert "for the whole run (Precondition 4)" in preconditions
    assert "holds the `sel` prompts, verifiers, and results in every step" in process
    assert "until the candidate is frozen" not in preconditions
    assert "until the candidate is frozen" not in process


@pytest.mark.parametrize("root", SHIPPED_ROOTS)
def test_run_and_bundle_contract_is_documented(root: str) -> None:
    skill = " ".join(_skill_md(root).split())
    fmt = " ".join(
        (_skill_dir(root) / "references" / "eval-set-format.md").read_text(encoding="utf-8").split()
    )
    assert "`skillopt.py run`" in skill
    assert "0 results written, 1 results written with a task `UNVERIFIED`, 2 refused" in skill
    assert "run any binary on `PATH`" in skill
    assert "a directory hashes as one whole bundle" in skill
    assert "Every `command` runs as you and may start any binary on `PATH`" in fmt
    assert "There is no shell" in fmt or "there is no shell" in fmt
    assert "`timeout`: required" in fmt
    assert "only the direct child is killed" in fmt


def test_documented_exit_codes_for_run(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "SKILL.md").write_text("skill\n", encoding="utf-8")
    py = Path(sys.executable).name
    env_path = str(Path(sys.executable).parent)

    def run(tasks: dict[str, object], out: Path) -> subprocess.CompletedProcess[str]:
        eval_path = _write_json(
            tmp_path / "eval.json", {"splits": {"sel": list(tasks)}, "tasks": tasks}
        )
        path = _skill_dir(".claude") / "scripts" / "skillopt.py"
        return subprocess.run(
            [sys.executable, str(path), "run", "--eval", eval_path, "--bundle", str(bundle),
             "--role", "candidate", "--out-dir", str(out)],
            cwd=tmp_path,
            env={**os.environ, "PATH": env_path + os.pathsep + os.environ.get("PATH", "")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )  # fmt: skip

    ok = {"command": [py, "-c", "pass"], "timeout": 30, "expect_exit": 0}
    out = tmp_path / "out"
    result = run({"a": ok}, out)
    assert result.returncode == 0, result.stderr
    assert json.loads((out / "candidate_results.json").read_text(encoding="utf-8")) == {"a": True}

    missing = {"command": ["no-such-binary-6655"], "timeout": 5, "expect_exit": 0}
    assert run({"a": ok, "b": missing}, tmp_path / "out2").returncode == 1

    shell_string = {"command": "echo hi", "timeout": 5, "expect_exit": 0}
    refused = run({"a": shell_string}, tmp_path / "out3")
    assert refused.returncode == 2
    assert not (tmp_path / "out3").exists()
