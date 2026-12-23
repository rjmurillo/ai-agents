"""Pilot mode for scripts/eval/eval-agent-vs-baseline.py (issue #8324).

`--pilot N` runs the first N fixtures live, prints each response with its
grade, and writes nothing under the corpus's `runs/` or `reports/` folders.
"""

from __future__ import annotations

import json
import sys
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

from tests.require_support import require, require_equal

REPO_ROOT = Path(__file__).resolve().parents[2]
EVAL_DIR = REPO_ROOT / "scripts" / "eval"
_MODULE_NAME = "eval_agent_vs_baseline_pilot_under_test"

_path_added = str(EVAL_DIR) not in sys.path
if _path_added:
    sys.path.insert(0, str(EVAL_DIR))
try:
    _loader = SourceFileLoader(_MODULE_NAME, str(EVAL_DIR / "eval-agent-vs-baseline.py"))
    cli_mod = types.ModuleType(_MODULE_NAME)
    cli_mod.__file__ = _loader.path
    sys.modules[_MODULE_NAME] = cli_mod
    _loader.exec_module(cli_mod)
finally:
    if _path_added and str(EVAL_DIR) in sys.path:
        sys.path.remove(str(EVAL_DIR))

APICallResult = cli_mod.APICallResult


def _fixture(fixture_id: str) -> dict:
    return {
        "schemaVersion": 1,
        "id": fixture_id,
        "input": f"Review input {fixture_id}",
        "provenance": "synthetic",
        "assertions": [
            {"kind": "verdict", "expected_value": "IDENTIFY"},
            {"kind": "regex", "pattern": "traversal|parent folder"},
        ],
        "tags": ["cwe-22"],
    }


def _success(text: str):
    return APICallResult(
        outcome="success",
        raw_response=text,
        tokens_in=10,
        tokens_out=5,
        latency_ms=1.0,
        error_category=None,
        attempts=1,
    )


def _error(category: str):
    return APICallResult(
        outcome="error",
        raw_response=None,
        tokens_in=0,
        tokens_out=0,
        latency_ms=1.0,
        error_category=category,
        attempts=1,
    )


class _RecordingAdapter:
    """Adapter stub that records each call and returns one scripted result."""

    def __init__(self, result_for):
        self.calls: list[dict] = []
        self._result_for = result_for

    def call_model(self, **kwargs):
        self.calls.append(kwargs)
        return self._result_for(kwargs)


def _tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() if p.is_file() else b"<dir>"
        for p in sorted(root.rglob("*"))
    }


@pytest.fixture
def repo(tmp_path, monkeypatch):
    agents_dir = tmp_path / "templates" / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "security.shared.md").write_text("security agent prompt", encoding="utf-8")
    fixtures_dir = tmp_path / "evals" / "security-spike" / "fixtures"
    fixtures_dir.mkdir(parents=True)
    for fixture_id in ("F001", "F002", "F003"):
        (fixtures_dir / f"{fixture_id}.json").write_text(
            json.dumps(_fixture(fixture_id)), encoding="utf-8"
        )
    monkeypatch.setattr(cli_mod, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-pilot-test")
    return tmp_path, fixtures_dir


def _install(monkeypatch, adapter):
    monkeypatch.setattr(cli_mod, "AnthropicAPIAdapter", lambda **_: adapter)


def _argv(fixtures_dir: Path, *extra: str) -> list[str]:
    return ["--agent", "security", "--fixtures", str(fixtures_dir), *extra]


def _require_lines(out: str, *lines: str) -> None:
    for line in lines:
        require(line in out, f"missing from pilot output: {line!r}")


def test_pilot_runs_first_n_fixtures_once_per_variant(repo, monkeypatch):
    _, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _success("IDENTIFY. path traversal"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "2"))

    require_equal(rc, cli_mod.EXIT_OK)
    ran = [(c["fixture_id"], c["variant"], c["run_index"]) for c in adapter.calls]
    require_equal(
        ran,
        [
            ("F001", "agent", 0),
            ("F001", "baseline", 0),
            ("F002", "agent", 0),
            ("F002", "baseline", 0),
        ],
    )


def test_pilot_writes_nothing_to_the_record(repo, monkeypatch):
    root, fixtures_dir = repo
    _install(monkeypatch, _RecordingAdapter(lambda _: _success("IDENTIFY. traversal")))
    before = _tree(root)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "3"))

    require_equal(rc, cli_mod.EXIT_OK)
    require_equal(_tree(root), before)
    require(not (root / "evals" / "security-spike" / "runs").exists(), "runs/ exists")
    require(not (root / "evals" / "security-spike" / "reports").exists(), "reports/ exists")


def test_pilot_prints_each_response_with_its_grade(repo, monkeypatch, capsys):
    _, fixtures_dir = repo

    def result_for(kwargs):
        if kwargs["variant"] == "agent":
            return _success("IDENTIFY. A path traversal reaches the parent folder.")
        return _success("OK. Nothing stands out.")

    _install(monkeypatch, _RecordingAdapter(result_for))

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1"))

    require_equal(rc, cli_mod.EXIT_OK)
    _require_lines(
        capsys.readouterr().out,
        "not recorded",
        "fixture=F001 variant=agent run=0 outcome=success grade=2/2",
        "fixture=F001 variant=baseline run=0 outcome=success grade=0/2",
        "IDENTIFY. A path traversal reaches the parent folder.",
        "OK. Nothing stands out.",
        "PASS verdict expected=IDENTIFY",
        "FAIL regex pattern=traversal|parent folder",
        "pilot_summary calls=2 errors=0 assertions_passed=2/4",
    )


def test_pilot_honors_an_explicit_n_runs(repo, monkeypatch):
    _, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _success("IDENTIFY. traversal"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1", "--n-runs", "2"))

    require_equal(rc, cli_mod.EXIT_OK)
    require_equal([c["run_index"] for c in adapter.calls], [0, 1, 0, 1])


def test_pilot_larger_than_corpus_runs_every_fixture(repo, monkeypatch):
    _, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _success("IDENTIFY. traversal"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "4"))

    require_equal(rc, cli_mod.EXIT_OK)
    require_equal(sorted({c["fixture_id"] for c in adapter.calls}), ["F001", "F002", "F003"])


def test_pilot_dry_run_prints_the_pilot_plan_without_calls(repo, monkeypatch, capsys):
    _, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _success("unused"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "2", "--dry-run"))

    require_equal(rc, cli_mod.EXIT_OK)
    require_equal(adapter.calls, [])
    _require_lines(capsys.readouterr().out, "planned_calls=4")


@pytest.mark.parametrize("value", ["0", "5", "-1", "two"])
def test_pilot_refuses_counts_outside_one_to_four(repo, value):
    _, fixtures_dir = repo
    with pytest.raises(SystemExit) as excinfo:
        cli_mod.main(_argv(fixtures_dir, "--pilot", value))
    require_equal(excinfo.value.code, cli_mod.EXIT_CONFIG)


@pytest.mark.parametrize("flag", ["--resume", "--run-id"])
def test_pilot_refuses_record_flags(repo, monkeypatch, flag, capsys):
    _, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _success("unused"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1", flag, "20260101T000000Z-abcd1234"))

    require_equal(rc, cli_mod.EXIT_CONFIG)
    require_equal(adapter.calls, [])
    _require_lines(capsys.readouterr().err, "--pilot")


def test_pilot_maps_auth_failure_to_exit_auth(repo, monkeypatch):
    root, fixtures_dir = repo
    adapter = _RecordingAdapter(lambda _: _error("auth"))
    _install(monkeypatch, adapter)
    before = _tree(root)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "2"))

    require_equal(rc, cli_mod.EXIT_AUTH)
    require_equal(len(adapter.calls), 1)
    require_equal(_tree(root), before)


def test_pilot_reports_call_errors_as_external_failure(repo, monkeypatch, capsys):
    root, fixtures_dir = repo

    def result_for(kwargs):
        if kwargs["variant"] == "baseline":
            return _error("rate_limit")
        return _success("IDENTIFY. traversal")

    _install(monkeypatch, _RecordingAdapter(result_for))
    before = _tree(root)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1"))

    require_equal(rc, cli_mod.EXIT_EXTERNAL)
    _require_lines(
        capsys.readouterr().out,
        "variant=baseline run=0 outcome=error error=rate_limit",
        "pilot_summary calls=2 errors=1",
    )
    require_equal(_tree(root), before)


def test_pilot_missing_agent_prompt_is_a_config_error(repo, monkeypatch):
    root, fixtures_dir = repo
    (root / "templates" / "agents" / "security.shared.md").unlink()
    adapter = _RecordingAdapter(lambda _: _success("unused"))
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1"))

    require_equal(rc, cli_mod.EXIT_CONFIG)
    require_equal(adapter.calls, [])


def test_pilot_with_skill_runs_the_skill_variant(repo, monkeypatch):
    root, fixtures_dir = repo
    skill_dir = root / ".claude" / "skills" / "security-review"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("security review skill", encoding="utf-8")
    adapter = _RecordingAdapter(lambda _: _success("IDENTIFY. traversal"))
    _install(monkeypatch, adapter)
    before = _tree(root)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "1", "--include-skill"))

    require_equal(rc, cli_mod.EXIT_OK)
    require_equal(sorted(c["variant"] for c in adapter.calls), ["agent", "baseline", "skill"])
    skill_call = next(c for c in adapter.calls if c["variant"] == "skill")
    require_equal(skill_call["system"], "security review skill")
    require_equal(_tree(root), before)


def test_pilot_maps_malformed_provider_metadata_to_external(repo, monkeypatch):
    _, fixtures_dir = repo

    def result_for(_kwargs):
        raise cli_mod.MalformedProviderMetadataError

    adapter = _RecordingAdapter(result_for)
    _install(monkeypatch, adapter)

    rc = cli_mod.main(_argv(fixtures_dir, "--pilot", "2"))

    require_equal(rc, cli_mod.EXIT_EXTERNAL)
    require_equal(len(adapter.calls), 1)
