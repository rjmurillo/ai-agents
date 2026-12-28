"""The gateway pair in durable and routing Claude children (issue #7647).

`_durable_process.claude_child_env` builds the environment for both. No CLI and
no hub starts here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.eval._credential_test_support import reset_cache
from tests.eval._durable_live_test_support import cli as durable_cli
from tests.eval._durable_live_test_support import fake_runner, load, stream_text
from tests.eval._gateway_test_support import GATEWAY_TOKEN, clear_claude_env, export_gateway
from tests.eval._routing_runner_test_support import cli as routing_cli
from tests.eval.test_routing_claude import StreamRunner, _invoke

gateway = sys.modules["_claude_gateway"]
process = sys.modules["_durable_process"]
errors = sys.modules["_eval_errors"]
transport = sys.modules["_transport_record"]
routing_claude = sys.modules["_routing_claude"]

_PAIR = {"ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"}
_BUILDERS = [process.claude_child_env, routing_claude.claude_routing_env]


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_claude_env(monkeypatch)
    reset_cache()


def _down(**_kwargs: object) -> None:
    raise errors.GatewayUnusableError("no answer from 127.0.0.1:8319")


@pytest.mark.parametrize("build", _BUILDERS)
def test_the_pair_reaches_the_child_and_other_names_do_not(
    monkeypatch: pytest.MonkeyPatch, build: Any
) -> None:
    export_gateway(monkeypatch)
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "HTTPS_PROXY", "UNRELATED"):
        monkeypatch.setenv(name, "must-not-pass")

    env = build()

    assert env["ANTHROPIC_AUTH_TOKEN"] == GATEWAY_TOKEN
    assert env["ANTHROPIC_BASE_URL"] == "http://127.0.0.1:8319"
    assert "must-not-pass" not in env.values()
    assert env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] == "1"


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.parametrize("alone", [*sorted(_PAIR), "blank token"])
def test_half_a_pair_is_stripped(monkeypatch: pytest.MonkeyPatch, build: Any, alone: str) -> None:
    if alone == "blank token":
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:8319")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", " ")
    else:
        monkeypatch.setenv(alone, "http://127.0.0.1:8319")
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: must-not-pass")

    env = build()

    assert not {*_PAIR, "ANTHROPIC_CUSTOM_HEADERS"} & set(env)
    record = transport.transport_record(provider="claude-cli")
    assert record["payer"] == "subscription"
    assert record["credential_steps"] == ["existing-login"]
    assert record["endpoint_host"] == "api.anthropic.com"


def test_the_record_names_the_gateway_step_host_and_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: secret-header")

    process.claude_child_env()

    record = transport.transport_record(provider="claude-cli")
    assert record["payer"] == "gateway"
    assert record["credential_steps"] == ["gateway"]
    assert record["endpoint_host"] == "127.0.0.1:8319"
    assert record["inherited_settings"] == ["ANTHROPIC_CUSTOM_HEADERS"]
    assert GATEWAY_TOKEN not in json.dumps(record) and "secret-header" not in json.dumps(record)


def test_the_check_is_direct_because_the_child_has_no_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    seen: list[dict[str, object]] = []
    monkeypatch.setattr(process, "require_reachable_gateway", lambda **kw: seen.append(kw))

    process.claude_child_env()

    assert seen == [{"child_has_proxy": False}]


def _durable_run(
    monkeypatch: pytest.MonkeyPatch, out: Path, *, leak: bool = False, **said: Any
) -> tuple[int, list[dict[str, str]]]:
    """Run the CLI over one task. Returns (exit code, the environment of each child).

    With `leak`, the fake agent copies its token into the files it may edit and
    into the name of a new file. Its stream names the token as a model and a tool.
    """
    scenario = load("RB-01-bounded-implementation")
    if leak:
        said |= {"model": GATEWAY_TOKEN, "tools": ("Edit", GATEWAY_TOKEN)}
    fake = fake_runner(scenario, ["known_good"], stdout=lambda _i: stream_text(**said))
    envs: list[dict[str, str]] = []

    def runner(argv: Any, **kwargs: Any) -> Any:
        envs.append(kwargs["env"])
        done = fake(argv, **kwargs)
        if leak:
            named = f"{kwargs['env']['ANTHROPIC_AUTH_TOKEN']}.txt"
            (Path(kwargs["cwd"]) / named).write_text("x", encoding="utf-8")
        for name in scenario.allowed_paths if leak else ():
            with (Path(kwargs["cwd"]) / name).open("a", encoding="utf-8") as handle:
                handle.write(f"# token = {kwargs['env']['ANTHROPIC_AUTH_TOKEN']}\n")
        return done

    real = durable_cli.run_experiment
    monkeypatch.setattr(durable_cli.shutil, "which", lambda _name: "/fake/claude")
    monkeypatch.setattr(durable_cli, "load_corpus", lambda _root: [scenario])
    monkeypatch.setattr(durable_cli, "run_experiment", lambda *a, **k: real(*a, runner=runner, **k))
    return durable_cli.main(["--live", "--use-stored-login", "--output-dir", str(out)]), envs


def test_a_durable_run_records_its_gateway(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    export_gateway(monkeypatch)

    _, envs = _durable_run(monkeypatch, tmp_path)

    assert envs and all(_PAIR <= set(env) for env in envs)
    text = (tmp_path / "run-summary.json").read_text(encoding="utf-8")
    assert json.loads(text)["transport"]["payer"] == "gateway"
    assert GATEWAY_TOKEN not in text


def test_a_durable_run_stops_on_a_gateway_that_is_down(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setattr(process, "require_reachable_gateway", _down)

    code, envs = _durable_run(monkeypatch, tmp_path)

    assert code == durable_cli.EXIT_HARNESS_FAILURE and envs == []
    assert "error: no answer from 127.0.0.1:8319" in capsys.readouterr().err


class _Backend:
    """Stands in for `LiveBackend`; `run_planned` is faked, so nothing calls it."""

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        return None

    def __enter__(self) -> _Backend:
        return self

    def __exit__(self, *_exc: object) -> None:
        return None


def _routing_run(
    monkeypatch: pytest.MonkeyPatch, out: Path, harnesses: list[str], **fields: object
) -> list[Any]:
    """Drive `_run_live` over one row per harness; each row builds its real child env.

    `fields` join the graded result, as the changed paths of a real run do.
    """

    def planned(row: Any, *_args: object) -> Any:
        if row.harness == "claude":
            routing_claude.claude_routing_env()
        return SimpleNamespace(status=routing_cli.RunStatus.ACCEPTED)

    monkeypatch.setattr(routing_cli, "LiveBackend", _Backend)
    monkeypatch.setattr(routing_cli, "run_planned", planned)
    monkeypatch.setattr(
        routing_cli, "result_to_dict", lambda _result: {"status": "ACCEPTED", **fields}
    )
    monkeypatch.setattr(routing_cli, "require_pinned_versions", lambda *_: None)
    rows = [
        SimpleNamespace(scenario_id="S", arm="A", harness=name, harness_version="1")
        for name in harnesses
    ]
    code = routing_cli._run_live(
        SimpleNamespace(planned=rows),
        SimpleNamespace(strategy_for=lambda *_: None),
        {"S": None},
        out,
        real_home=True,
        budget=routing_cli.InvocationBudget(9),
        repetitions=1,
        probe=lambda _name: "1",
    )
    items = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    return [code, *items]


def test_a_routing_row_records_the_transport_for_claude_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)

    code, claude, codex = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude", "codex"])

    assert code == routing_cli.EXIT_OK
    assert claude["transport"]["credential_steps"] == ["gateway"]
    assert claude["transport"]["endpoint_host"] == "127.0.0.1:8319"
    assert GATEWAY_TOKEN not in json.dumps(claude)
    assert "transport" not in codex


def test_a_routing_run_stops_on_a_gateway_that_is_down(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setattr(process, "require_reachable_gateway", _down)

    code, *rows = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude", "claude"])

    assert code == routing_cli.EXIT_HARNESS_FAILURE
    assert [row["status"] for row in rows] == ["NOT_RUN", "NOT_RUN"]
    assert all("no answer from" in row["reason"] for row in rows)
    assert "error: run stopped, no answer from 127.0.0.1:8319" in capsys.readouterr().err


def test_a_hub_error_in_a_routing_row_loses_the_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: Bearer header-secret\nx-n: 401")
    echoed = f"API Error: 401 invalid token {GATEWAY_TOKEN} header-secret"
    result = {"type": "result", "subtype": "success", "is_error": True, "result": echoed}
    init = {"type": "system", "subtype": "init", "apiKeySource": "none"}
    stdout = f"{json.dumps(init)}\n{json.dumps(result)}\n"

    seen = _invoke(StreamRunner(stdout, returncode=1, stderr=echoed))

    assert "API Error: 401 invalid token [redacted] [redacted]" in seen.failure_detail
    assert GATEWAY_TOKEN not in repr(seen) and "header-secret" not in repr(seen)


def test_a_secret_goes_before_the_detail_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    export_gateway(monkeypatch)
    limit = routing_claude._DETAIL_LIMIT

    for used in range(limit - len(GATEWAY_TOKEN), limit):
        detail = routing_claude.clean_detail("x" * used + f" {GATEWAY_TOKEN}")
        assert GATEWAY_TOKEN[:4] not in detail


def test_a_header_value_does_not_change_what_a_run_reports(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The stream is read before anything is removed from it."""
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-role: assistant")
    init = {"type": "system", "subtype": "init", "apiKeySource": "none"}
    said = {"type": "assistant", "message": {"model": "claude-haiku-5-5", "content": []}}
    result = {"type": "result", "subtype": "success", "is_error": False, "result": "Done."}

    seen = _invoke(StreamRunner("".join(f"{json.dumps(e)}\n" for e in (init, said, result))))

    assert seen.observed_model == "claude-haiku-5-5"


def test_a_token_the_agent_repeats_is_not_saved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)

    _durable_run(monkeypatch, tmp_path, leak=True)

    saved = [path.read_text(encoding="utf-8") for path in tmp_path.rglob("*") if path.is_file()]
    assert any("token = [redacted]" in text for text in saved)
    assert any('"[redacted]"' in text for text in saved)
    printed = capsys.readouterr()
    assert not any(GATEWAY_TOKEN in text for text in [*saved, printed.out, printed.err])


def test_a_token_in_a_changed_path_does_not_reach_a_routing_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)
    grade = {"changed_paths": [f"src/{GATEWAY_TOKEN}.py"], GATEWAY_TOKEN: 3}

    _, row = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude"], grades=(grade,))

    assert row["grades"] == [{"changed_paths": ["src/[redacted].py"], "[redacted]": 3}]


@pytest.mark.parametrize(
    ("env", "leaked"),
    [
        ({"ANTHROPIC_BASE_URL": "https://user-name:p%40ss-word@hub/"}, "user-name p@ss-word"),
        ({"ANTHROPIC_BASE_URL": "https://user-name:p%40ss-word@hub/"}, "p%40ss-word"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=query%2Fsecret"}, "query/secret"),
        ({"ANTHROPIC_BASE_URL": "https://hub/path-secret/"}, "/path-secret"),
        ({"ANTHROPIC_BASE_URL": "https://[bad-secret"}, "https://[bad-secret"),
        ({"ANTHROPIC_CUSTOM_HEADERS": 'x: quo"te\\secret'}, json.dumps('quo"te\\secret')),
        ({"ANTHROPIC_CUSTOM_HEADERS": "x: s\u00e9cret-key"}, json.dumps("s\u00e9cret-key")),
    ],
)
def test_each_form_of_a_gateway_secret_is_removed(env: dict[str, str], leaked: str) -> None:
    seen = gateway.redact_gateway_secrets(leaked, env).strip('"')

    assert set(seen.split()) == {"[redacted]"}


def test_text_without_a_secret_is_kept() -> None:
    env = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8319", "ANTHROPIC_AUTH_TOKEN": "short"}
    env["ANTHROPIC_CUSTOM_HEADERS"] = "Accept: application/json"
    text = "http://127.0.0.1:8319 is a short url for application/json"

    assert gateway.redact_gateway_secrets(text, env) == text
    assert gateway.redact_gateway_secrets(text, {}) == text


def test_a_hub_error_in_a_durable_summary_loses_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)

    _durable_run(monkeypatch, tmp_path, leak=True, subtype=f"error_{GATEWAY_TOKEN}")

    printed = capsys.readouterr().out
    assert "error_[redacted]" in printed and GATEWAY_TOKEN not in printed
