"""The gateway pair in durable and routing Claude children (issue #7647).

`_durable_process.claude_child_env` builds the environment for both. No CLI and
no hub starts here.
"""

from __future__ import annotations

import contextlib
import json
import socket
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

from tests.eval._credential_test_support import reset_cache
from tests.eval._durable_live_test_support import cli as durable_cli
from tests.eval._durable_live_test_support import fake_runner, load, stream_text
from tests.eval._gateway_test_support import GATEWAY_TOKEN, clear_claude_env, export_gateway
from tests.eval._routing_runner_test_support import cli as routing_cli
from tests.eval.test_routing_claude import StreamRunner, _invoke
from tests.lib.expectations import expect, expect_equal

if TYPE_CHECKING:
    from collections.abc import Callable

process = sys.modules["_durable_process"]
check = sys.modules["eval_transport.gateway_check"]
redaction = sys.modules["eval_transport.redaction"]
transport = sys.modules["eval_transport.record"]
routing_claude = sys.modules["_routing_claude"]

_PAIR = {"ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN"}
_BUILDERS = [process.claude_child_env, routing_claude.claude_routing_env]


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch) -> None:
    clear_claude_env(monkeypatch)
    reset_cache()


def _down(**_kwargs: bool) -> None:
    message = "no answer from 127.0.0.1:8319"
    raise check.GatewayUnusableError(message)


@pytest.mark.parametrize("build", _BUILDERS)
def test_the_pair_reaches_the_child_and_other_names_do_not(
    monkeypatch: pytest.MonkeyPatch, build: Callable[[], dict[str, str]]
) -> None:
    export_gateway(monkeypatch)
    for name in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "HTTPS_PROXY", "UNRELATED"):
        monkeypatch.setenv(name, "must-not-pass")

    env = build()

    expect_equal(env["ANTHROPIC_AUTH_TOKEN"], GATEWAY_TOKEN)
    expect_equal(env["ANTHROPIC_BASE_URL"], "http://127.0.0.1:8319")
    expect("must-not-pass" not in env.values(), '"must-not-pass" is in env.values()')
    expect_equal(env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"], "1")


@pytest.mark.parametrize("build", _BUILDERS)
@pytest.mark.parametrize("alone", [*sorted(_PAIR), "blank token"])
def test_half_a_pair_is_stripped(
    monkeypatch: pytest.MonkeyPatch, build: Callable[[], dict[str, str]], alone: str
) -> None:
    if alone == "blank token":
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://127.0.0.1:8319")
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", " ")
    else:
        monkeypatch.setenv(alone, "http://127.0.0.1:8319")
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: must-not-pass")

    env = build()

    expect(
        not {*_PAIR, "ANTHROPIC_CUSTOM_HEADERS"} & set(env),
        'unexpected: {*_PAIR, "ANTHROPIC_CUSTOM_HEADERS"} & set(env)',
    )
    record = transport.transport_record(provider="claude-cli")
    expect_equal(record["payer"], "subscription")
    expect_equal(record["credential_steps"], ["existing-login"])
    expect_equal(record["endpoint_host"], "api.anthropic.com")


def test_the_record_names_the_gateway_step_host_and_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: secret-header")

    process.claude_child_env()

    record = transport.transport_record(provider="claude-cli")
    expect_equal(record["payer"], "gateway")
    expect_equal(record["credential_steps"], ["gateway"])
    expect_equal(record["endpoint_host"], "127.0.0.1:8319")
    expect_equal(record["inherited_settings"], ["ANTHROPIC_CUSTOM_HEADERS"])
    expect(GATEWAY_TOKEN not in json.dumps(record), "GATEWAY_TOKEN is in json.dumps(record)")
    expect("secret-header" not in json.dumps(record), '"secret-header" is in json.dumps(record)')


def test_the_check_is_direct_because_the_child_has_no_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    seen: list[dict[str, object]] = []
    monkeypatch.setattr(process, "require_reachable_gateway", lambda **kw: seen.append(kw))

    process.claude_child_env()

    expect_equal(seen, [{"child_has_proxy": False}])


def _durable_run(
    monkeypatch: pytest.MonkeyPatch,
    out: Path,
    *,
    leak: bool = False,
    subtype: str = "success",
    harness: str = "claude",
) -> tuple[int, list[dict[str, str]]]:
    """Run the CLI over one task.

    With `leak`, the fake agent copies its token into the files it may edit and
    into the name of a new file. Its stream names the token as a model and a tool.

    Returns:
        The exit code and the environment of each child.
    """
    scenario = load("RB-01-bounded-implementation")
    stream = stream_text(subtype=subtype)
    if leak:
        stream = stream_text(subtype=subtype, model=GATEWAY_TOKEN, tools=("Edit", GATEWAY_TOKEN))
    fake = fake_runner(scenario, ["known_good"], stdout=lambda _i: stream)
    envs: list[dict[str, str]] = []

    def runner(argv: list[str], *, cwd: Path, env: dict[str, str], **options: str | float | None):
        envs.append(env)
        done = fake(argv, cwd=cwd, env=env, **options)
        if leak:
            token = env["ANTHROPIC_AUTH_TOKEN"]
            (Path(cwd) / f"{token}.txt").write_text("x", encoding="utf-8")
            for name in scenario.allowed_paths:
                with (Path(cwd) / name).open("a", encoding="utf-8") as handle:
                    handle.write(f"# token = {token}\n")
        return done

    real = durable_cli.run_experiment
    monkeypatch.setattr(durable_cli.shutil, "which", lambda name: f"/fake/{name}")
    monkeypatch.setattr(durable_cli, "_codex_version", lambda: "1")
    monkeypatch.setattr(durable_cli, "load_corpus", lambda _root: [scenario])
    monkeypatch.setattr(durable_cli, "run_experiment", lambda *a, **k: real(*a, runner=runner, **k))
    argv = ["--live", "--use-stored-login", "--harness", harness, "--output-dir", str(out)]
    return durable_cli.main(argv), envs


def test_a_durable_run_records_its_gateway(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    export_gateway(monkeypatch)

    _, envs = _durable_run(monkeypatch, tmp_path)

    expect(envs, "not true: envs")
    expect(all(_PAIR.issubset(env) for env in envs), "each child gets both gateway values")
    text = (tmp_path / "run-summary.json").read_text(encoding="utf-8")
    expect_equal(json.loads(text)["transport"]["payer"], "gateway")
    expect(GATEWAY_TOKEN not in text, "GATEWAY_TOKEN is in text")


def test_a_durable_run_stops_on_a_gateway_that_is_down(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setattr(check, "_FAULTS", {})
    monkeypatch.setattr(check, "_PRINTED", set())
    monkeypatch.setattr(process, "require_reachable_gateway", check.require_reachable_gateway)

    with socket.socket() as unused:
        # Bound and not listening, so a connection to it is refused.
        unused.bind(("127.0.0.1", 0))
        address = f"127.0.0.1:{unused.getsockname()[1]}"
        monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://{address}")
        code, envs = _durable_run(monkeypatch, tmp_path)

    expect_equal(code, durable_cli.EXIT_HARNESS_FAILURE)
    expect_equal(envs, [])
    expect_equal(capsys.readouterr().err.count(address), 1)


def _routing_run(
    monkeypatch: pytest.MonkeyPatch, out: Path, harnesses: list[str], **fields: tuple[dict, ...]
) -> list:
    """Run the live command over one row per harness; each row builds its real child env.

    `fields` join the graded result, as the changed paths of a real run do.

    Returns:
        The exit code, then each saved row.
    """

    def planned(row: SimpleNamespace, *_args: SimpleNamespace) -> SimpleNamespace:
        if row.harness == "claude":
            routing_claude.claude_routing_env()
        return SimpleNamespace(status=routing_cli.RunStatus.ACCEPTED)

    # `run_planned` is faked, so nothing calls the backend.
    monkeypatch.setattr(routing_cli, "LiveBackend", lambda *_a, **_k: contextlib.nullcontext())
    monkeypatch.setattr(routing_cli, "run_planned", planned)
    monkeypatch.setattr(
        routing_cli, "result_to_dict", lambda _result: {"status": "ACCEPTED", **fields}
    )
    monkeypatch.setattr(routing_cli, "require_pinned_versions", lambda *_: None)
    rows = [
        SimpleNamespace(scenario_id="S", arm="A", harness=name, harness_version="1")
        for name in harnesses
    ]
    plan = SimpleNamespace(planned=rows, problems=[])
    config = SimpleNamespace(strategy_for=lambda *_: None)
    monkeypatch.setattr(routing_cli, "load_config", lambda _path: config)
    monkeypatch.setattr(
        routing_cli, "load_corpus", lambda _path: [SimpleNamespace(scenario_id="S")]
    )
    monkeypatch.setattr(routing_cli, "build_plan", lambda *_: plan)
    monkeypatch.setattr(routing_cli, "require_live_authorization", lambda *_a, **_k: None)
    monkeypatch.setattr(routing_cli, "installed_version", lambda _name: "1")
    code = routing_cli.main(
        ["--live", "--output", str(out), "--real-home", "--max-invocations", "9"]
    )
    items = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    return [code, *items]


def test_a_routing_row_records_the_transport_for_claude_only(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)

    code, claude, codex = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude", "codex"])

    expect_equal(code, routing_cli.EXIT_OK)
    expect_equal(claude["transport"]["credential_steps"], ["gateway"])
    expect_equal(claude["transport"]["endpoint_host"], "127.0.0.1:8319")
    expect(GATEWAY_TOKEN not in json.dumps(claude), "GATEWAY_TOKEN is in json.dumps(claude)")
    expect("transport" not in codex, '"transport" is in codex')


def test_a_routing_run_stops_on_a_gateway_that_is_down(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setattr(process, "require_reachable_gateway", _down)

    code, *rows = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude", "claude"])

    expect_equal(code, routing_cli.EXIT_HARNESS_FAILURE)
    expect_equal([row["status"] for row in rows], ["NOT_RUN", "NOT_RUN"])
    expect(
        all("no answer from" in row["reason"] for row in rows),
        'not true: all("no answer from" in row["reason"] for row in rows)',
    )
    expect(
        "error: run stopped, no answer from 127.0.0.1:8319" in capsys.readouterr().err,
        '"error: run stopped, no answer from 127.0.0.1:8319" is missing from capsy...',
    )


def test_a_hub_error_in_a_routing_row_loses_the_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    export_gateway(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-key: Bearer header-secret\nx-n: 401")
    echoed = f"API Error: 401 invalid token {GATEWAY_TOKEN} header-secret"
    result = {"type": "result", "subtype": "success", "is_error": True, "result": echoed}
    result["terminal_reason"] = GATEWAY_TOKEN
    init = {"type": "system", "subtype": "init", "apiKeySource": "none"}
    stdout = f"{json.dumps(init)}\n{json.dumps(result)}\n"

    seen = _invoke(StreamRunner(stdout, returncode=1, stderr=echoed))

    expect(
        "API Error: 401 invalid token [redacted] [redacted]" in seen.failure_detail,
        '"API Error: 401 invalid token [redacted] [redacted]" is missing from seen...',
    )
    expect(GATEWAY_TOKEN not in repr(seen), "GATEWAY_TOKEN is in repr(seen)")
    expect("header-secret" not in repr(seen), '"header-secret" is in repr(seen)')


def test_a_secret_goes_before_the_detail_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    export_gateway(monkeypatch)
    limit = len(routing_claude.clean_detail("x" * 9999)) - len("...")

    for used in range(limit - len(GATEWAY_TOKEN), limit):
        detail = routing_claude.clean_detail("x" * used + f" {GATEWAY_TOKEN}")
        expect(GATEWAY_TOKEN[:4] not in detail, "GATEWAY_TOKEN[:4] is in detail")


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

    expect_equal(seen.observed_model, "claude-haiku-5-5")


def test_a_token_the_agent_repeats_is_not_saved(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)

    _durable_run(monkeypatch, tmp_path, leak=True)

    saved = [path.read_text(encoding="utf-8") for path in tmp_path.rglob("*") if path.is_file()]
    expect(
        any("token = [redacted]" in text for text in saved),
        'not true: any("token = [redacted]" in text for text in saved)',
    )
    expect(
        any('"[redacted]"' in text for text in saved),
        "not true: any('\"[redacted]\"' in text for text in saved)",
    )
    printed = capsys.readouterr()
    expect(
        not any(GATEWAY_TOKEN in text for text in [*saved, printed.out, printed.err]),
        "unexpected: any(GATEWAY_TOKEN in text for text in [*saved, printed.out, p...",
    )


def test_a_token_in_a_changed_path_does_not_reach_a_routing_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)
    # A header value can equal a result key. The key stays, so a reader still finds it.
    monkeypatch.setenv("ANTHROPIC_CUSTOM_HEADERS", "x-field: changed_paths")
    grade = {"changed_paths": [f"src/{GATEWAY_TOKEN}.py"]}

    _, row = _routing_run(monkeypatch, tmp_path / "rows.jsonl", ["claude"], grades=(grade,))

    expect_equal(row["grades"], [{"changed_paths": ["src/[redacted].py"]}])


def _with_headers(headers: str) -> dict[str, str]:
    env = {"ANTHROPIC_BASE_URL": "https://hub/", "ANTHROPIC_AUTH_TOKEN": "outer-inner-secret-end"}
    return env | {"ANTHROPIC_CUSTOM_HEADERS": headers}


@pytest.mark.parametrize(
    ("env", "leaked"),
    [
        ({"ANTHROPIC_BASE_URL": "https://user-name:p%40ss-word@hub/"}, "user-name p@ss-word"),
        ({"ANTHROPIC_BASE_URL": "https://user-name:p%40ss-word@hub/"}, "p%40ss-word"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=query%2Fsecret"}, "query/secret"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=a%2Fquery%2Bkey&v=1"}, "a%2Fquery%2Bkey"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=a%2Fquery%2Bkey&v=1"}, "a/query+key"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=a/query-key"}, "a%2Fquery-key a%2fquery-key"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?bare-query-key&v=1"}, "bare-query-key"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=a%2Fquery%2Bkey"}, "a%2fquery%2bkey"),
        ({"ANTHROPIC_AUTH_TOKEN": "tok&en<9>"}, r"tok\u0026en\u003c9\u003e"),
        ({"ANTHROPIC_AUTH_TOKEN": "tok/en+value=="}, "tok%2Fen%2Bvalue%3D%3D tok\\/en+value=="),
        ({"ANTHROPIC_BASE_URL": "https://hub/path-secret/"}, "/path-secret"),
        ({"ANTHROPIC_BASE_URL": "https://hub/k/path-secret-123456/v1"}, "path-secret-123456"),
        ({"ANTHROPIC_BASE_URL": "https://[bad-secret"}, "https://[bad-secret"),
        ({"ANTHROPIC_AUTH_TOKEN": "tok!en/va*lue(1)"}, "tok!en%2Fva*lue(1)"),
        ({"ANTHROPIC_AUTH_TOKEN": "t\u00f6k&token-1"}, "t\u00f6k\\u0026token-1"),
        (_with_headers('x: quo"te\\secret'), json.dumps('quo"te\\secret')),
        (_with_headers("x: s\u00e9cret-key"), json.dumps("s\u00e9cret-key")),
        (_with_headers("Cookie: session=cookie-secret; a=b"), "cookie-secret"),
        (_with_headers('Authorization: Key id="k1",sig="sig-secret";a=b'), "sig-secret"),
        (_with_headers("x: inner-secret"), "outer-inner-secret-end"),
        (_with_headers("x: end-of-it"), "outer-inner-secret-end-of-it"),
        (_with_headers('Authorization: Key token="a,quoted-key"'), "a,quoted-key"),
        (_with_headers("x-keys: first-secret,second-secret"), "second-secret"),
        ({"ANTHROPIC_BASE_URL": "https://u:%A3latin-one%C2@hub"}, "\u00a3latin-one\u00a3"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?a~query-key"}, "a%7Equery-key"),
        ({"ANTHROPIC_BASE_URL": "https://hub/?key=a%20query%20key"}, "a+query+key"),
        ({"ANTHROPIC_AUTH_TOKEN": "tok/en\U0001f511&key"}, r"tok%2Fen\ud83d\udd11\u0026key"),
        ({"ANTHROPIC_AUTH_TOKEN": r"new\token\key"}, r"new\token\key new\\token\\key"),
        ({"ANTHROPIC_AUTH_TOKEN": r"new%41token\key"}, r"new%41token\\key"),
    ],
)
def test_each_form_of_a_gateway_secret_is_removed(env: dict[str, str], leaked: str) -> None:
    seen = redaction.redact_gateway_secrets(leaked, env).strip('"')

    expect_equal(set(seen.split()), {"[redacted]"})


@pytest.mark.parametrize(
    ("before", "token"), [("C:\\", "new-token-value"), ("100%", "abcdef-token-1")]
)
def test_a_secret_that_completes_an_escape_is_removed(before: str, token: str) -> None:
    """The decoded text loses the first letters of the token, the raw text does not."""
    seen = redaction.redact_gateway_secrets(before + token, {"ANTHROPIC_AUTH_TOKEN": token})

    expect_equal(seen, f"{before}[redacted]")


def test_a_near_match_of_a_backslash_run_is_fast() -> None:
    """A pattern with one choice per character needs seconds for this text."""
    text = "\\" * 44 + "!"
    start = time.monotonic()

    seen = redaction.redact_gateway_secrets(text, {"ANTHROPIC_AUTH_TOKEN": "\\" * 24 + "x"})

    expect_equal(seen, text)
    expect(time.monotonic() - start < 1, "the redaction took a second or more")


def test_only_the_secret_leaves_an_escaped_text() -> None:
    env = {"ANTHROPIC_AUTH_TOKEN": "new/token-key"}
    text = r'{"a\u00e9": "50%25 \"%s\" C:\\%s \u00e9"} caf\u00e9'

    for echo in ("new/token-key", r"new\/token-key", "new%2Ftoken-key"):
        seen = redaction.redact_gateway_secrets(text.replace("%s", echo), env)
        expect_equal(seen, text.replace("%s", "[redacted]"))


def test_a_header_that_no_child_gets_changes_no_text() -> None:
    env = {"ANTHROPIC_CUSTOM_HEADERS": "x-role: assistant"}

    expect_equal(
        redaction.redact_gateway_secrets("the assistant stopped", env), "the assistant stopped"
    )


def test_text_without_a_secret_is_kept() -> None:
    env = {"ANTHROPIC_BASE_URL": "http://127.0.0.1:8319/anthropic/v1"}
    env |= {"ANTHROPIC_AUTH_TOKEN": "short", "ANTHROPIC_CUSTOM_HEADERS": "Accept: application/json"}
    env["ANTHROPIC_BASE_URL"] += "?api_version=&v=1"
    text = "http://127.0.0.1:8319 is a short url of anthropic for application/json api_version="

    expect_equal(redaction.redact_gateway_secrets(text, env), text)
    expect_equal(redaction.redact_gateway_secrets(text, {}), text)
    # The decoded form of this token is too short to be a secret, so it stays.
    literal = {"ANTHROPIC_AUTH_TOKEN": "%41%42%43"}
    expect_equal(redaction.redact_gateway_secrets("xx ABC yy", literal), "xx ABC yy")


def test_a_hub_error_in_a_durable_summary_loses_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)

    _durable_run(monkeypatch, tmp_path, leak=True, subtype=f"error_{GATEWAY_TOKEN}")

    printed = capsys.readouterr().out
    saved = (tmp_path / "run-summary.json").read_text(encoding="utf-8")
    for text in (printed, saved):
        expect("error_[redacted]" in text, '"error_[redacted]" is missing from the summary')
        expect(GATEWAY_TOKEN not in text, "GATEWAY_TOKEN is in the summary")


def test_a_refused_durable_report_does_not_print_the_token(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    export_gateway(monkeypatch)

    def refuse(_records: list) -> None:
        message = f"different configurations: {GATEWAY_TOKEN}"
        raise durable_cli.DurableOutcomeError(message)

    monkeypatch.setattr(durable_cli, "build_report", refuse)

    code, _ = _durable_run(monkeypatch, tmp_path)

    expect_equal(code, durable_cli.EXIT_HARNESS_FAILURE)
    printed = capsys.readouterr().err
    expect("different configurations: [redacted]" in printed, "the cause is missing from stderr")
    expect(GATEWAY_TOKEN not in printed, "GATEWAY_TOKEN is in stderr")


def test_a_codex_durable_run_writes_no_transport(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    export_gateway(monkeypatch)

    _durable_run(monkeypatch, tmp_path, harness="codex")

    summary = json.loads((tmp_path / "run-summary.json").read_text(encoding="utf-8"))
    expect_equal(summary["harness"], "codex")
    expect("transport" not in summary, "a Codex run wrote a transport block")
