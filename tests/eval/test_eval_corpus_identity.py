"""Deterministic producer-to-gate eval for ADR-087 corpus identity."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from tests.eval import test_eval_rule_activation as rule_eval
from tests.eval.test_optimize_artifact_cli import oa
from tests.lib.expectations import expect, expect_equal

pytest_plugins = ("pytester",)

EVAL_DIR = Path(__file__).resolve().parents[2] / "scripts" / "eval"
DIGEST = re.compile(r"\A[0-9a-f]{64}\Z")


CONFIG_ERROR = 2
_ReportPair = tuple[Path, Path]


def _run(capsys: pytest.CaptureFixture[str], *args: str | Path) -> tuple[int, dict]:
    capsys.readouterr()
    code = oa.main([str(arg) for arg in args])
    output = capsys.readouterr()
    return code, json.loads(output.out)


def _extract(capsys: pytest.CaptureFixture[str], kind: str, *reports: Path) -> dict:
    code, report = _run(capsys, "extract", "--kind", kind, "--input", *reports)
    expect(code == 0, json.dumps(report))
    return report


def _mock_rule_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def measure(
        _key: str,
        _rule: dict,
        _rule_id: str,
        scenario: dict,
        _model: str,
        **_options: bool | int | str | None,
    ) -> dict:
        negative = scenario["expected_gate"] == rule_eval.eval_mod.NEGATIVE_GATE
        return {
            "id": scenario["id"],
            "negative_case": negative,
            "mechanisms": {
                arm: {
                    "scores": {
                        "activation_score": score,
                        "citation_score": score,
                        "behavior_score": score,
                    }
                }
                for arm, score in (("baseline", 1), ("description", 4), ("full", 4))
            },
        }

    monkeypatch.setattr(rule_eval.eval_mod, "_load_api_key", lambda: "stub")
    monkeypatch.setattr(rule_eval.eval_mod, "verify_model_available", lambda *_: None)
    monkeypatch.setattr(rule_eval.eval_mod, "eval_one_scenario", measure)


def _score_rule_pair(
    cases: Path, output: Path, monkeypatch: pytest.MonkeyPatch, *options: str
) -> _ReportPair:
    reports = output, output.with_stem(f"{output.stem}-second")
    for report in reports:
        monkeypatch.setattr(
            sys, "argv", ["eval", "--scenarios", str(cases), "--output", str(report), *options]
        )
        expect_equal(rule_eval.eval_mod.main(), 0)
    return reports


@pytest.fixture
def rule_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[_ReportPair, _ReportPair, _ReportPair]:
    _mock_rule_model(monkeypatch)
    scenarios = [
        {"id": "S1", "input": "x", "expected_gate": "apply-rule"},
        {"id": "N1", "input": "y", "expected_gate": rule_eval.eval_mod.NEGATIVE_GATE},
    ]
    cases = tmp_path / "scenarios.json"
    reports = (tmp_path / "base.json", tmp_path / "repeat.json", tmp_path / "changed.json")
    pairs = []
    for report, rows in zip(
        reports,
        (
            scenarios,
            list(reversed(scenarios)),
            [{**scenarios[0], "input": "different"}, scenarios[1]],
        ),
        strict=True,
    ):
        cases.write_text(
            json.dumps({"rule_path": ".claude/rules/core.md", "scenarios": rows}), encoding="utf-8"
        )
        pairs.append(_score_rule_pair(cases, report, monkeypatch))
    original, repeat, changed = pairs
    return original, repeat, changed


@pytest.fixture
def hook_reports(pytester: pytest.Pytester) -> tuple[Path, Path, Path]:
    tmp_path = pytester.path
    suite = tmp_path / "test_hook.py"
    verdict = tmp_path / "verdict.txt"
    reports = (tmp_path / "base.json", tmp_path / "repeat.json", tmp_path / "changed.json")
    test = (
        "from pathlib import Path\n"
        "def test_hook():\n"
        "    assert Path('verdict.txt').read_text() == 'pass'\n"
        "def test_second_case():\n"
        "    assert True\n"
        "def test_third_case():\n"
        "    assert True\n"
    )
    suite.write_text(test, encoding="utf-8")
    for report in reports:
        failed = report == reports[1]
        verdict.write_text("fail" if failed else "pass", encoding="utf-8")
        if report == reports[2]:
            suite.write_text(test.replace("assert True", "assert 2 + 2 == 4"), encoding="utf-8")
        scorer = EVAL_DIR.parent / "eval_hook.py"
        # On the base commit the documented hook scorer is plain pytest.
        if scorer.exists():
            command = [str(scorer), "--output", str(report), "--", "-q"]
        else:
            command = ["-m", "pytest", "-q", "--junitxml", str(report)]
        result = pytester.run(sys.executable, *command, suite.name, timeout=30)
        expect(result.ret == int(failed), result.stdout.str() + result.stderr.str())
    return reports


def test_rule_identity_is_stable_across_scenario_order(
    rule_reports: tuple[_ReportPair, _ReportPair, _ReportPair],
    capsys: pytest.CaptureFixture[str],
) -> None:
    incumbent, repeat, _ = rule_reports
    identity = _extract(capsys, "rule", *incumbent)["corpus"]
    expect(DIGEST.fullmatch(identity or ""), f"missing rule corpus identity: {identity!r}")
    expect_equal(_extract(capsys, "rule", incumbent[0], repeat[0])["corpus"], identity)


def test_rule_reduction_refuses_changed_content_under_the_same_ids(
    rule_reports: tuple[_ReportPair, _ReportPair, _ReportPair],
    capsys: pytest.CaptureFixture[str],
) -> None:
    incumbent, _, changed = rule_reports
    code, report = _run(capsys, "extract", "--kind", "rule", "--input", incumbent[0], changed[0])
    expect_equal(code, CONFIG_ERROR)
    expect("corpus" in report["error"], report["error"])


def test_rule_reduction_accepts_checkout_and_pinned_skill(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _mock_rule_model(monkeypatch)
    cases = rule_eval.eval_mod.REPO_ROOT / "tests/evals/rule-scenarios/csharp.json"
    checkout = _score_rule_pair(cases, tmp_path / "checkout.json", monkeypatch)
    pinned = _score_rule_pair(cases, tmp_path / "pinned.json", monkeypatch, "--skill-ref", "HEAD")
    identity = _extract(capsys, "rule", *checkout)["corpus"]
    expect_equal(_extract(capsys, "rule", checkout[0], pinned[0])["corpus"], identity)


def test_routed_rule_identity_tracks_the_competitor_catalog(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _mock_rule_model(monkeypatch)
    skills = tmp_path / ".claude" / "skills"
    monkeypatch.setattr(rule_eval.eval_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(rule_eval.eval_mod, "SKILLS_DIR", skills)
    monkeypatch.setattr(rule_eval.eval_mod, "SKILLS_DIRS", (skills,))

    target = skills / "target" / "SKILL.md"
    competitor = skills / "competitor" / "SKILL.md"
    reference = target.parent / "references" / "rules.md"
    reference.parent.mkdir(parents=True)
    competitor.parent.mkdir(parents=True)
    reference.write_text("Reference body\n", encoding="utf-8")
    cases = tmp_path / "scenarios.json"
    cases.write_text(
        json.dumps(
            {
                "skill_path": target.relative_to(tmp_path).as_posix(),
                "reference_path": reference.relative_to(tmp_path).as_posix(),
                "scenarios": [
                    {"id": "S1", "input": "x", "expected_gate": "apply-rule"},
                    {
                        "id": "N1",
                        "input": "y",
                        "expected_gate": rule_eval.eval_mod.NEGATIVE_GATE,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    identities = []
    for target_desc, competitor_desc in (
        ("draft notes", "review notes"),
        ("draft specs", "review notes"),
        ("draft specs", "review specs"),
    ):
        target.write_text(f"---\ndescription: {target_desc}\n---\n", encoding="utf-8")
        competitor.write_text(f"---\ndescription: {competitor_desc}\n---\n", encoding="utf-8")
        reports = _score_rule_pair(
            cases, tmp_path / "result.json", monkeypatch, "--distractors", "1"
        )
        identities.append(_extract(capsys, "rule", *reports)["corpus"])

    original, edited_target, edited_competitor = identities
    expect_equal(original, edited_target)
    expect(
        edited_target != edited_competitor, "the competing description did not change the corpus"
    )


def test_hook_identity_is_stable_when_verdicts_change(
    hook_reports: tuple[Path, Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    incumbent, repeat, _ = hook_reports
    before, after = (_extract(capsys, "hook", path) for path in (incumbent, repeat))
    expect(before["results"] != after["results"], "the hook verdict did not change")
    expect(DIGEST.fullmatch(before["corpus"] or ""), "missing hook corpus identity")
    expect_equal(after["corpus"], before["corpus"])


def test_hook_corpus_tracks_pytest_loaded_conftest(pytester: pytest.Pytester) -> None:
    suite = pytester.makepyfile("def test_collected(shared_value): pass")
    conftest = pytester.path / "conftest.py"
    sources = "import pytest\n@pytest.fixture\ndef shared_value(): return "
    scorer = EVAL_DIR.parent / "eval_hook.py"
    identities = set()
    for value in ("1", "2"):
        conftest.write_text(sources + value + "\n", encoding="utf-8")
        report = pytester.path / f"{value}.json"
        result = pytester.run(
            sys.executable, str(scorer), "--output", str(report), "--", suite.name
        )
        expect(result.ret == 0, result.stdout.str() + result.stderr.str())
        identities.add(json.loads(report.read_text(encoding="utf-8"))["fixture_set_sha"])
    expect_equal(len(identities), 2)


@pytest.mark.parametrize("mode", ["--collect-only", "--setup-only", "--setup-plan"])
def test_hook_scorer_refuses_a_run_without_test_calls(pytester: pytest.Pytester, mode: str) -> None:
    suite = pytester.makepyfile("def test_collected(): pass")
    report = pytester.path / "report.json"
    scorer = EVAL_DIR.parent / "eval_hook.py"
    result = pytester.run(
        sys.executable, str(scorer), "--output", str(report), "--", mode, suite.name
    )
    expect_equal(result.ret, CONFIG_ERROR)
    expect(not report.exists(), "pytest wrote a report without measuring the test body")


@pytest.mark.parametrize("kind", ["rule", "hook"])
def test_gate_refuses_changed_content_before_charging(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    before_report, _, after_report = request.getfixturevalue(f"{kind}_reports")
    if kind == "rule":
        before, after = (_extract(capsys, kind, *pair) for pair in (before_report, after_report))
    else:
        before, after = (_extract(capsys, kind, path) for path in (before_report, after_report))
    expect_equal(before["results"].keys(), after["results"].keys())
    inputs = [tmp_path / "before.json", tmp_path / "after.json"]
    for path, result in zip(inputs, (before, after), strict=True):
        path.write_text(json.dumps(result), encoding="utf-8")
    tasks = tmp_path / "tasks.txt"
    tasks.write_text("\n".join(before["results"]) + "\n", encoding="utf-8")
    split = tmp_path / "split.json"
    pin = ["--corpus", before["corpus"]] if before["corpus"] else []
    code, draw = _run(
        capsys,
        "split",
        "--tasks",
        tasks,
        "--seed",
        "7689",
        "--min-sel",
        "1",
        "--out",
        split,
        *pin,
    )
    expect(code == 0, json.dumps(draw))
    fingerprint = draw["fingerprint"]
    ledger = tmp_path / "ledger"
    monkeypatch.setenv("EVAL_LEDGER_DIR", str(ledger))
    code, verdict = _run(
        capsys,
        "gate",
        "--incumbent",
        inputs[0],
        "--candidate",
        inputs[1],
        "--split",
        split,
        "--incumbent-fingerprint",
        fingerprint,
        "--max-consultations",
        "1",
    )
    expect_equal(code, 1)
    expect(not verdict["compared"], "gate compared two different corpora")
    expect_equal(verdict["consultations"], 0)
    expect("corpus" in verdict["reason"], verdict["reason"])
    expect(not ledger.exists(), "mismatch opened a ledger")
