"""End-to-end proof of the past-bug replay stage on a planted history, with no model.

A 21-pair git history plants one bug class (a swallowed exception) and fixes it.
The test runs the shipped CLI through mine, freeze, validate, build-prompts, and
score. Three simulated reviewers read the real prompts the CLI built:

    baseline     finds nothing.
    memorized    a rule that lists the train files it was written from. It flags
                 a change only when it touches one of those files.
    generalized  a rule that states the class: flag `except Exception:` followed
                 by `pass`. It flags any change that shows the pattern.

The held-out split must tell them apart: memorized lifts train only and fails
with `memorized_overfit`; generalized catches held-out bugs and passes.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import bootstrap_replay
import pytest
import replay_split as split

from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

from .replay_helpers import SURFACE, new_repo, planted_history, run_checked, vetted_from, write_json

if TYPE_CHECKING:
    from collections.abc import Callable

    from bootstrap_mine import Payload

PAIRS = 21


def _cli(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, Payload]:
    code = bootstrap_replay.main(list(argv))
    return code, json.loads(capsys.readouterr().out)


def _review_files(prompt: Payload) -> list[str]:
    return re.findall(r"^\+\+\+ b/(\S+)$", prompt["user"], re.MULTILINE)


def _memorized(prompt: Payload, train_files: set[str]) -> str:
    hits = [f for f in _review_files(prompt) if f in train_files]
    return "\n".join(f"FINDING: {f}:5 | error-handling | swallows errors" for f in hits) or (
        "NO FINDINGS"
    )


def _generalized(prompt: Payload) -> str:
    if re.search(r"^\+\s*except Exception:\n\+\s*pass$", prompt["user"], re.MULTILINE):
        path = _review_files(prompt)[0]
        return f"FINDING: {path}:5 | error-handling | the handler swallows every read error"
    return "NO FINDINGS"


@pytest.fixture
def frozen(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> Payload:
    repo = new_repo(tmp_path / "repo")
    planted = planted_history(repo, PAIRS)
    out = tmp_path / "work"
    code, mined = _cli(capsys, "mine", "--repo", str(repo), "--out", str(out / "mined.json"))
    verify_equal(code, 0)
    verify_equal(mined["examined"]["candidates_emitted"], PAIRS)
    candidates = json.loads((out / "mined.json").read_text(encoding="utf-8"))["candidates"]
    verify_equal({c["introducer"] for c in candidates}, {p["introducer"] for p in planted})
    vetted = write_json(tmp_path / "vetted.json", vetted_from(candidates))
    code, frozen_out = _cli(
        capsys,
        "freeze",
        "--vetted",
        str(vetted),
        "--repo",
        str(repo),
        "--split-strategy",
        "stratified",
        "--exclude",
        "*.generated.py",
        "--seed",
        "proof",
        "--out",
        str(out / "frozen.json"),
        "--train-out",
        str(out / "author" / "train.json"),
    )
    verify(code == 0, str(frozen_out))
    cases = json.loads((out / "frozen.json").read_text(encoding="utf-8"))["cases"]
    verify_equal(
        {c["introducer"]["diff_sha256"] for c in cases}, {c["diff_sha256"] for c in candidates}
    )
    verify_equal(frozen_out["corpus_mode"], "gated")
    verify_equal(frozen_out["splits"], {"sel": 7, "train": 14})
    return {
        "repo": repo,
        "out": out,
        "record": json.loads((out / "frozen.json").read_text(encoding="utf-8")),
    }


def _prompts(
    capsys: pytest.CaptureFixture[str],
    frozen: Payload,
    condition: str,
    skill: Path | None = None,
    *,
    context: str = "diff_only",
) -> list[Payload]:
    target = frozen["out"] / f"prompts-{condition}-{skill.stem if skill else 'none'}.jsonl"
    argv = [
        "build-prompts",
        "--frozen",
        str(frozen["out"] / "frozen.json"),
        "--repo",
        str(frozen["repo"]),
        "--condition",
        condition,
        "--context",
        context,
        "--out",
        str(target),
    ]
    if skill:
        argv += ["--skill", str(skill)]
    code, payload = _cli(capsys, *argv)
    verify(code == 0, str(payload))
    return [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]


def _score(
    capsys: pytest.CaptureFixture[str],
    frozen: Payload,
    rows: list[Payload],
    name: str,
) -> tuple[int, Payload]:
    results = frozen["out"] / f"results-{name}.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return _cli(
        capsys, "score", "--frozen", str(frozen["out"] / "frozen.json"), "--results", str(results)
    )


def _rows(
    prompts: list[Payload], reviewer: Callable[[Payload], str], condition: str
) -> list[Payload]:
    return [
        {"case_id": p["case_id"], "condition": condition, "trial": t, "output": reviewer(p)}
        for p in prompts
        for t in range(2 if p["split"] == "sel" else 1)
    ]


def test_freeze_rejects_aliased_outputs_before_writing(
    frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    target = tmp_path / "author.json"
    code, result = _cli(
        capsys,
        "freeze",
        "--vetted",
        str(tmp_path / "vetted.json"),
        "--repo",
        str(frozen["repo"]),
        "--seed",
        "proof",
        "--out",
        str(tmp_path / "work" / ".." / target.name),
        "--train-out",
        str(target),
    )
    verify_equal(code, 2)
    verify(not target.exists())
    verify("--train-out" in result["message"])


def test_freeze_removes_the_training_view_when_the_frozen_write_fails(
    frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    view = tmp_path / "retry" / "train.json"
    argv = ["freeze", "--vetted", str(tmp_path / "vetted.json"), "--repo", str(frozen["repo"])]
    argv += ["--split-strategy", "stratified", "--exclude", "*.generated.py", "--seed", "proof"]
    locked = tmp_path / "locked"
    locked.mkdir(mode=0o500)
    if os.access(locked, os.W_OK):
        pytest.skip("this user can write to a read-only directory")
    blocked = [*argv, "--out", str(locked / "frozen.json"), "--train-out", str(view)]
    code, result = _cli(capsys, *blocked)
    verify_equal(code, 3)
    verify("cannot write" in result["message"], str(result))
    verify(not view.exists())
    retry = [*argv, "--out", str(tmp_path / "retry" / "frozen.json"), "--train-out", str(view)]
    code, result = _cli(capsys, *retry)
    verify(code == 0, str(result))
    verify(view.exists())


def test_invalid_guidance_encoding_is_a_configuration_error(
    frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    invalid = tmp_path / "invalid.md"
    invalid.write_bytes(b"\xff")
    for option in ("--skill", "--system"):
        code, result = _cli(
            capsys,
            "validate",
            "--frozen",
            str(frozen["out"] / "frozen.json"),
            "--repo",
            str(frozen["repo"]),
            option,
            str(invalid),
        )
        verify_equal(code, 2)
        verify_equal(result["error"], "config")
        verify(option in result["message"])


def test_train_view_hides_every_held_out_case(frozen: Payload) -> None:
    view_text = (frozen["out"] / "author" / "train.json").read_text(encoding="utf-8")
    view = json.loads(view_text)
    held_out = [c for c in frozen["record"]["cases"] if c["split"] == "sel"]
    verify_equal(len(view["cases"]), 14)
    for case in held_out:
        verify(case["introducer"]["sha"] not in view_text)
        verify(case["expected_finding"]["fix_sha"] not in view_text)
        verify(case["expected_finding"]["defect_files"][0] not in view_text)


def test_memorized_rule_fails_and_generalized_rule_passes(
    frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    view = json.loads((frozen["out"] / "author" / "train.json").read_text(encoding="utf-8"))
    train_files = {c["expected_finding"]["defect_files"][0] for c in view["cases"]}
    memorized_rule = tmp_path / "memorized.md"
    memorized_rule.write_text("Flag these files: " + ", ".join(sorted(train_files)), "utf-8")
    general_rule = tmp_path / "general.md"
    general_rule.write_text(
        "Flag `except Exception:` followed by `pass` as error-handling.", "utf-8"
    )

    baseline = _rows(_prompts(capsys, frozen, "baseline"), lambda _p: "NO FINDINGS", "baseline")
    memorized = _rows(
        _prompts(capsys, frozen, "with_skill", memorized_rule),
        lambda p: _memorized(p, train_files),
        "with_skill",
    )
    general = _rows(
        _prompts(capsys, frozen, "with_skill", general_rule), _generalized, "with_skill"
    )

    code, report = _score(capsys, frozen, baseline + memorized, "memorized")
    verify_equal(code, 1)
    verify_equal(report["verdict"], "memorized_overfit")
    verify_equal(report["train"]["delta"], 1.0)
    verify_equal(report["sel"]["delta"], 0.0)

    code, report = _score(capsys, frozen, baseline + general, "general")
    verify_equal(code, 0)
    verify_equal(report["verdict"], "generalized")
    verify_equal(report["sel"]["with_skill"]["catch_rate"], 1.0)
    verify_equal(report["sel"]["reference"]["catch_rate"], 0.0)
    verify_equal(len(report["sel"]["gains"]), 7)
    verify_equal(report["sel"]["with_skill"]["line_hit_rate"], 1.0)


@pytest.mark.parametrize("split", ["train", "sel"])
def test_a_rule_quoting_a_fix_is_refused(
    split: str, frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    case = next(c for c in frozen["record"]["cases"] if c["split"] == split)
    leaky = tmp_path / "leaky.md"
    expected = case["expected_finding"]
    checks = {
        "fix sha": expected["fix_sha"][:9],
        "fix subject": expected["fix_subject"],
        "defect summary": expected["defect_summary"],
        "fix line": SURFACE.splitlines()[-1],
    }
    for reason, content in checks.items():
        leaky.write_text(content, "utf-8")
        code, payload = _cli(
            capsys,
            "validate",
            "--frozen",
            str(frozen["out"] / "frozen.json"),
            "--repo",
            str(frozen["repo"]),
            "--skill",
            str(leaky),
        )
        verify_equal(code, 2)
        verify(reason in payload["message"])


def test_historical_replay_rebuilds_prompts_before_accepting(
    frozen: Payload, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    skill = tmp_path / "rule.txt"
    skill.write_text("Flag silently swallowed exceptions as error-handling.", encoding="utf-8")
    rows = []
    for arm in ("baseline", "with_skill"):
        prompts = _prompts(
            capsys,
            frozen,
            arm,
            skill if arm == "with_skill" else None,
            context="worktree_at_introducer",
        )
        for prompt in prompts:
            verify("Historical source" in prompt["user"])
            verify("cannot read" not in prompt["user"])
            held_out = prompt["split"] == "sel"
            n = 7 if held_out else 1
            for trial in range(n):
                row = {
                    "case_id": prompt["case_id"],
                    "condition": arm,
                    "trial": trial,
                    "prompt_sha256": prompt["prompt_sha256"],
                    "model": "offline",
                    "output": _generalized(prompt) if arm == "with_skill" else "NO FINDINGS",
                }
                rows.append(row)
                if arm == "baseline" and held_out:
                    rows.append(dict(row, condition="null_control"))
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    argv = [
        "score",
        "--aggregate",
        "--repo",
        str(frozen["repo"]),
        "--frozen",
        str(frozen["out"] / "frozen.json"),
        "--results",
        str(results),
        "--skill",
        str(skill),
    ]
    code, report = _cli(capsys, *argv)
    verify(code == 0, str(report))
    verify_equal(report["verdict"], "generalized")
    verify_equal(report["review_context"], "worktree_at_introducer")
    verify_equal(report["aggregate"]["with_skill"]["delta"], 1)
    verify_equal(report["aggregate"]["null_as_candidate"]["verdict"], "no_transfer")
    skill.write_text("A different draft", encoding="utf-8")
    code, report = _cli(capsys, *argv)
    verify_equal(code, 2)
    verify("prompt digest mismatch" in report["message"])


def test_export_runs_through_skillopt_pair_gate(
    frozen: Payload, capsys: pytest.CaptureFixture[str]
) -> None:
    prompts = _prompts(capsys, frozen, "baseline")
    rows = _rows(prompts, _generalized, "with_skill")
    for arm in ("baseline", "null_control"):
        rows.extend(_rows(prompts, lambda _p: "NO FINDINGS", arm))
    out = frozen["out"]
    _score(capsys, frozen, rows, "bridge")
    code, report = _cli(
        capsys,
        "export-skillopt",
        "--frozen",
        str(out / "frozen.json"),
        "--results",
        str(out / "results-bridge.jsonl"),
        "--skill",
        "review",
        "--out-dir",
        str(out),
    )
    verify(code == 0, str(report))
    script = Path(__file__).resolve().parents[4] / ".claude/skills/skillopt/scripts/skillopt.py"
    digest = hashlib.sha256(b"").hexdigest()
    result = run_checked(
        [
            sys.executable,
            str(script),
            "pair-gate",
            "--eval",
            str(out / "eval.json"),
            "--incumbent-results",
            str(out / "incumbent_results.json"),
            "--candidate-results",
            str(out / "candidate_results.json"),
            "--null-results",
            str(out / "null_results.json"),
            "--incumbent-sha256",
            digest,
            "--null-sha256",
            digest,
        ],
        timeout=30,
    )
    verify_equal(json.loads(result)["verdict"], "ACCEPT_PARETO")


def test_freeze_reports_the_advisory_entry_threshold(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = new_repo(tmp_path / "repo")
    planted_history(repo, 5)
    mined = tmp_path / "mined.json"
    _cli(capsys, "mine", "--repo", str(repo), "--out", str(mined))
    candidates = json.loads(mined.read_text(encoding="utf-8"))["candidates"]
    vetted = write_json(tmp_path / "vetted.json", vetted_from(candidates))
    out = tmp_path / "frozen.json"
    train = tmp_path / "train" / "train.json"
    code, report = _cli(
        capsys, "freeze", "--vetted", str(vetted), "--repo", str(repo), "--seed", "s",
        "--out", str(out), "--train-out", str(train),
    )  # fmt: skip
    verify_equal(code, 1)
    verify_equal(report["replay"], "NOT RUN (insufficient confirmed pairs: n=5, need 6)")


@pytest.mark.parametrize("command", ["score", "export-skillopt"])
@pytest.mark.parametrize(
    ("change", "message"),
    [({"model": "b"}, "one reviewer model"), ({"served_model": "v2"}, "one served model")],
)
def test_plain_score_and_export_refuse_mixed_reviewer_identity(
    frozen: Payload,
    capsys: pytest.CaptureFixture[str],
    command: str,
    change: Payload,
    message: str,
) -> None:
    rows = _rows(_prompts(capsys, frozen, "baseline"), lambda _p: "NO FINDINGS", "baseline")
    rows = [dict(row, model="a", served_model="v1") for row in rows]
    rows = [*rows[:-1], {**rows[-1], **change}]
    results = frozen["out"] / "results-mixed.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    argv = [command, "--frozen", str(frozen["out"] / "frozen.json"), "--results", str(results)]
    if command == "export-skillopt":
        argv += ["--skill", "review", "--out-dir", str(frozen["out"] / "mixed")]
    code, report = _cli(capsys, *argv)
    verify_equal(code, 2)
    verify(message in report["message"], str(report))


def _frozen_with_summary(frozen: Payload, summary: str) -> Path:
    cases = [
        {**case, "expected_finding": {**case["expected_finding"], "defect_summary": summary}}
        for case in frozen["record"]["cases"]
    ]
    record = {**frozen["record"], "cases": cases, "cases_sha256": split.cases_digest(cases)}
    return write_json(frozen["out"] / "summary-frozen.json", record)


def test_a_summary_phrase_already_in_the_baseline_is_not_a_leak(
    frozen: Payload, capsys: pytest.CaptureFixture[str]
) -> None:
    path = _frozen_with_summary(frozen, "wrong output")
    argv = ["validate", "--frozen", str(path), "--repo", str(frozen["repo"])]
    code, report = _cli(capsys, *argv)
    verify(code == 0, str(report))
    skill = frozen["out"] / "novel.md"
    skill.write_text("Watch for a phrase only the skill carries.", encoding="utf-8")
    novel = _frozen_with_summary(frozen, "a phrase only the skill carries")
    code, report = _cli(capsys, "validate", "--frozen", str(novel), "--repo", str(frozen["repo"]))
    verify(code == 0, str(report))
    code, report = _cli(
        capsys,
        "validate",
        "--frozen",
        str(novel),
        "--repo",
        str(frozen["repo"]),
        "--skill",
        str(skill),
    )
    verify_equal(code, 2)
    verify("prompts carry fix content" in report["message"], str(report))


def test_fix_content_in_a_custom_system_prompt_is_a_leak(
    frozen: Payload, capsys: pytest.CaptureFixture[str]
) -> None:
    phrase = "a phrase only the operator carries"
    path = _frozen_with_summary(frozen, phrase)
    system = frozen["out"] / "system.md"
    system.write_text(f"Review the change. Watch for {phrase}.", encoding="utf-8")
    argv = ["validate", "--frozen", str(path), "--repo", str(frozen["repo"])]
    code, report = _cli(capsys, *argv)
    verify(code == 0, str(report))
    code, report = _cli(capsys, *argv, "--system", str(system))
    verify_equal(code, 2)
    verify("defect summary" in report["message"], str(report))
