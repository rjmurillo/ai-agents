"""Verify the replay runner's concurrent totals without a live provider."""

from __future__ import annotations

import hashlib
import json
import os
from importlib import import_module
from operator import itemgetter
from typing import TYPE_CHECKING

import pytest

from scripts.eval import skill_bootstrap_replay as runner
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "termination",
    [
        "token_limit",
        "incomplete",
        "refusal",
        "unknown",
        "invalid_header",
        "timeout",
        "rate_limit",
        "http:length",
        "http:max_tokens",
        "http:refusal",
        "http:",
        "http:stop",
        "http:end_turn",
        "http:stop_sequence",
    ],
)
def test_provider_termination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    termination: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def partial(
        _key: str,
        _messages: list[dict[str, str]],
        *,
        metadata: dict[str, str | bool],
        **_kwargs: str | int,
    ) -> str:
        if termination == "invalid_header":
            message = "Invalid header value: private-sentinel"
            raise ValueError(message)
        if termination == "timeout":
            message = "Anthropic API request timed out after 120s. private-sentinel"
            raise RuntimeError(message)
        if termination == "rate_limit":
            message = "Anthropic API returned HTTP 429: error=rate_limit; private-sentinel"
            raise RuntimeError(message)
        metadata["termination"] = termination
        if termination.startswith("http:"):
            metadata["termination"] = "unknown"
            metadata["max_tokens_applied"] = True
            reason = termination.removeprefix("http:")
            if reason:
                metadata["finish_reason"] = reason
        return "FINDING: app.py:4 | logic-error | wrong count"

    monkeypatch.setattr(import_module("_anthropic_api"), "call_api", partial)
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: "")
    prompt = tmp_path / "prompt.jsonl"
    rows = tmp_path / "rows.jsonl"
    view = tmp_path / "view.json"
    draft = tmp_path / "draft.md"
    data = {"case_id": "C1", "condition": "baseline", "split": "train", "system": "", "user": "x"}
    prompt.write_text(json.dumps(data), encoding="utf-8")
    view.write_text(
        json.dumps({"schema": "skill-bootstrap-replay-train-view/1", "cases": []}), encoding="utf-8"
    )
    allowed = termination in {"unknown", "http:stop", "http:end_turn", "http:stop_sequence"}
    expected = 0 if allowed else 3
    verify_equal(runner.main(["run", "--prompts", str(prompt), "--out", str(rows)]), expected)
    result = json.loads(rows.read_text(encoding="utf-8"))
    verify_equal("output" in result, allowed)
    verify_equal("error" in result, not allowed)
    verify("private-sentinel" not in str(result))
    verify_equal(runner.main(["author", "--train-view", str(view), "--out", str(draft)]), expected)
    verify_equal(draft.exists(), allowed)
    captured = capsys.readouterr()
    verify("private-sentinel" not in str(captured))
    if termination in {"timeout", "rate_limit"}:
        verify(termination in result["error"])
        verify(termination in captured.err)


@pytest.mark.parametrize(("fail_count", "code"), [(0, 0), (1, 0), (8, 3)])
def test_parallel_totals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_count: int,
    code: int,
) -> None:
    def fake_call(
        _key: str, _model: str, _system: str, user: str, _limit: int
    ) -> tuple[str, dict[str, int]]:
        if int(user) < fail_count:
            message = "offline"
            raise RuntimeError(message)
        return "NO FINDINGS", {"output_tokens": 11}

    monkeypatch.setattr(runner, "_call", fake_call)
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: "")
    prompts = tmp_path / "prompts.jsonl"
    out = tmp_path / "rows.jsonl"
    with prompts.open("w", encoding="utf-8") as stream:
        for i in range(8):
            prompt = {
                "case_id": f"C{i}",
                "condition": "baseline",
                "split": "train",
                "system": "review",
                "user": str(i),
            }
            print(json.dumps(prompt), file=stream)
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), code)
    stats = json.loads(capsys.readouterr().err.splitlines()[-1])
    verify_equal(stats, {"calls": 8, "errors": fail_count, "output_tokens": 11 * (8 - fail_count)})
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    verify_equal(len({row["case_id"] for row in rows}), len(rows))
    verify_equal(len(rows), 8)
    verify_equal(sum("error" in row for row in rows), fail_count)

    default_model = import_module("_anthropic_api").DEFAULT_MODEL
    for row in rows:
        user = row["case_id"][1:]
        messages = json.dumps(["review", user], separators=(",", ":")).encode("utf-8")
        verify_equal(row["prompt_sha256"], hashlib.sha256(messages).hexdigest())
        verify_equal(row["model"], default_model)

    # Resume an interrupted batch without silently resampling failed trials.
    retained = sorted(rows, key=itemgetter("case_id"))[:4]
    suffix = "" if fail_count == 1 else "\n"
    out.write_text("\n".join(map(json.dumps, retained)) + suffix, encoding="utf-8")
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), code)
    stats = json.loads(capsys.readouterr().err.splitlines()[-1])
    verify_equal(stats["calls"], 4)
    resumed = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    verify_equal(resumed[:4], retained)
    verify_equal(sorted(row["case_id"] for row in resumed), [f"C{i}" for i in range(8)])
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), 0)
    verify_equal(json.loads(capsys.readouterr().err.splitlines()[-1])["calls"], 0)


@pytest.mark.parametrize(
    "fault", ["model", "system", "user", "digest", "duplicate", "trial", "case", "condition"]
)
def test_resume_validates_rows_before_scheduling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    prompts = tmp_path / "prompts.jsonl"
    out = tmp_path / "rows.jsonl"
    prompt = {"case_id": "C1", "condition": "baseline", "split": "sel", "system": "", "user": "x"}
    row = {
        "case_id": "C1",
        "condition": "baseline",
        "model": runner.DEFAULT_MODEL,
        "prompt_sha256": import_module("replay_snapshot").prompt_digest(prompt),
        "trial": 0,
        "error": "timeout",
    }
    if fault in {"system", "user"}:
        prompt[fault] = "different"
    elif fault == "model":
        row["model"] = "different"
    elif fault == "digest":
        del row["prompt_sha256"]
    elif fault == "case":
        row["case_id"] = "C2"
    elif fault == "condition":
        row["condition"] = "not-an-arm"
    elif fault == "trial":
        row["trial"] = False
    stored = "\n".join([json.dumps(row)] * (2 if fault == "duplicate" else 1))
    prompts.write_text(json.dumps(prompt), encoding="utf-8")
    out.write_text(stored, encoding="utf-8")
    args = ["run", "--prompts", str(prompts), "--out", str(out)]
    verify_equal(runner.main(args), 2)
    verify_equal(out.read_text(encoding="utf-8"), stored)


def test_resume_rejects_a_row_without_a_terminal_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    prompts = tmp_path / "prompts.jsonl"
    out = tmp_path / "rows.jsonl"
    prompt = {"case_id": "C1", "condition": "baseline", "split": "sel", "system": "", "user": "x"}
    row = {
        "case_id": "C1",
        "condition": "baseline",
        "model": runner.DEFAULT_MODEL,
        "prompt_sha256": import_module("replay_snapshot").prompt_digest(prompt),
        "trial": 0,
    }
    prompts.write_text(json.dumps(prompt), encoding="utf-8")
    out.write_text(json.dumps(row), encoding="utf-8")
    args = ["run", "--prompts", str(prompts), "--out", str(out)]
    verify_equal(runner.main(args), 2)
    verify_equal(out.read_text(encoding="utf-8"), json.dumps(row))


@pytest.mark.parametrize("command", ["convert", "author"])
def test_non_object_input_file_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    source = tmp_path / "in.json"
    source.write_text("[]", encoding="utf-8")
    flag = "--corpus" if command == "convert" else "--train-view"
    verify_equal(runner.main([command, flag, str(source), "--out", str(tmp_path / "o")]), 2)
    verify_equal(json.loads(capsys.readouterr().err)["error"], "config")


@pytest.mark.parametrize("user", ["x", "changed"])
def test_overlapping_prompt_files_cannot_schedule_a_trial_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, user: str
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    a = tmp_path / "a.jsonl"
    b = tmp_path / "b.jsonl"
    out = tmp_path / "rows.jsonl"
    prompt = {"case_id": "C1", "condition": "baseline", "split": "sel", "system": "", "user": "x"}
    a.write_text(json.dumps(prompt), encoding="utf-8")
    b.write_text(json.dumps({**prompt, "user": user}), encoding="utf-8")
    verify_equal(runner.main(["run", "--prompts", str(a), str(b), "--out", str(out)]), 2)
    verify(not out.exists())


def _one_prompt(tmp_path: Path) -> Path:
    prompts = tmp_path / "prompts.jsonl"
    prompt = {"case_id": "C1", "condition": "baseline", "split": "sel", "system": "", "user": "x"}
    prompts.write_text(json.dumps(prompt), encoding="utf-8")
    return prompts


def test_run_refuses_an_unwritable_output_before_any_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    monkeypatch.setattr(runner, "_call", lambda *_: pytest.fail("provider call"))
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(blocker / "rows.jsonl")]
    verify_equal(runner.main(args), 2)
    verify_equal(runner.main([*args[:-1], str(tmp_path)]), 2)


def test_author_refuses_an_unwritable_output_before_the_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    monkeypatch.setattr(runner, "author_prompt", lambda *_: ("system", "user"))
    view = tmp_path / "view.json"
    view.write_text(json.dumps({"cases": []}), encoding="utf-8")
    blocker = tmp_path / "file"
    blocker.write_text("", encoding="utf-8")
    args = ["author", "--train-view", str(view), "--out", str(blocker / "rule.md")]
    verify_equal(runner.main(args), 2)


def test_run_creates_a_missing_output_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: "key")
    monkeypatch.setattr(runner, "_call", lambda *_: ("NO FINDINGS", {}))
    out = tmp_path / "new" / "rows.jsonl"
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out)]
    verify_equal(runner.main(args), 0)
    rows = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    # The default grid is the seven held-out trials the scorer requires.
    verify_equal(sorted(row["trial"] for row in rows), list(range(7)))


@pytest.mark.parametrize("flag", ["--sel-trials", "--train-trials", "--workers"])
@pytest.mark.parametrize("value", ["0", "-1"])
def test_run_rejects_nonpositive_counts(tmp_path: Path, flag: str, value: str) -> None:
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(tmp_path / "rows.jsonl")]
    with pytest.raises(SystemExit) as stop:
        runner.main([*args, flag, value])
    verify_equal(stop.value.code, 2)


def test_run_refuses_a_read_only_output_file_before_any_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    out = tmp_path / "rows.jsonl"
    out.write_text("", encoding="utf-8")
    out.chmod(0o444)
    monkeypatch.setattr(os, "access", lambda path, _mode: str(path) != str(out))
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out)]
    verify_equal(runner.main(args), 2)


def test_dry_run_creates_no_output_directory(tmp_path: Path) -> None:
    out = tmp_path / "new" / "rows.jsonl"
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out), "--dry-run"]
    verify_equal(runner.main(args), 0)
    verify(not out.parent.exists())


def test_author_refuses_a_directory_output_before_the_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    monkeypatch.setattr(runner, "author_prompt", lambda *_: ("system", "user"))
    view = tmp_path / "view.json"
    view.write_text(json.dumps({"cases": []}), encoding="utf-8")
    verify_equal(runner.main(["author", "--train-view", str(view), "--out", str(tmp_path)]), 2)
    verify("it is a directory" in capsys.readouterr().err)


def test_run_refuses_an_unwritable_directory_before_any_provider_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    out = tmp_path / "rows.jsonl"
    monkeypatch.setattr(os, "access", lambda path, _mode: str(path) != str(tmp_path))
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out)]
    verify_equal(runner.main(args), 2)
    verify("its directory is not writable" in capsys.readouterr().err)


@pytest.mark.parametrize("provider", ["codex-cli", "codex-subscription", " Codex-CLI "])
@pytest.mark.parametrize("command", ["run", "author"])
def test_replay_refuses_the_codex_cli_transport_before_any_provider_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    provider: str,
) -> None:
    monkeypatch.setenv("EVAL_PROVIDER", provider)
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    monkeypatch.setattr(runner, "_call", lambda *_: pytest.fail("provider call"))
    view = tmp_path / "view.json"
    view.write_text(json.dumps({"cases": []}), encoding="utf-8")
    out = tmp_path / "out.txt"
    args = {
        "run": ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out)],
        "author": ["author", "--train-view", str(view), "--out", str(out)],
    }[command]
    verify_equal(runner.main(args), 2)
    verify("disables its shell and file tools" in capsys.readouterr().err)
    verify(not out.exists())


@pytest.mark.parametrize(
    "provider", ["claude-cli", "codex-api", "openai", "copilot-cli", "anthropic"]
)
def test_replay_still_runs_on_other_transports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, provider: str
) -> None:
    monkeypatch.setenv("EVAL_PROVIDER", provider)
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: "key")
    monkeypatch.setattr(runner, "_call", lambda *_: ("NO FINDINGS", {}))
    out = tmp_path / "rows.jsonl"
    args = ["run", "--prompts", str(_one_prompt(tmp_path)), "--out", str(out)]
    verify_equal(runner.main(args), 0)


def test_replay_refuses_every_codex_cli_name_in_the_provider_registry() -> None:
    providers = import_module("_providers")
    predict = import_module("scripts.eval.actionability_predict")
    refused = {
        name
        for name in providers.known_provider_names()
        if providers.transport_name(name) == "codex_cli"
    }
    verify_equal(refused, set(predict.CODEX_CLI_PROVIDERS))
    verify_equal(providers.transport_name("openai"), "openai")


@pytest.mark.parametrize(
    ("stored", "selected", "code"),
    [
        ("claude_cli", "claude-code", 0),
        ("claude_cli", "claude-subscription", 0),
        (None, "claude-cli", 0),
        ("anthropic", "", 0),
        ("anthropic", "claude-cli", 2),
        ("claude_cli", "openai", 2),
    ],
)
def test_resume_binds_rows_to_the_selected_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stored: str | None,
    selected: str,
    code: int,
) -> None:
    monkeypatch.setattr(runner, "load_api_key_for_selected_provider", lambda: pytest.fail("key"))
    monkeypatch.setenv("EVAL_PROVIDER", selected)
    prompts = tmp_path / "prompts.jsonl"
    out = tmp_path / "rows.jsonl"
    prompt = {"case_id": "C1", "condition": "baseline", "split": "train", "system": "", "user": "x"}
    row = {
        "case_id": "C1",
        "condition": "baseline",
        "model": runner.DEFAULT_MODEL,
        "prompt_sha256": import_module("replay_snapshot").prompt_digest(prompt),
        "trial": 0,
        "output": "NO FINDINGS",
    }
    if stored:
        row["provider"] = stored
    prompts.write_text(json.dumps(prompt), encoding="utf-8")
    out.write_text(json.dumps(row) + "\n", encoding="utf-8")
    verify_equal(runner.main(["run", "--prompts", str(prompts), "--out", str(out)]), code)
    verify_equal(out.read_text(encoding="utf-8"), json.dumps(row) + "\n")
