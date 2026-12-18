"""Tests for wv_arms.py, wv_run.py, wv_pipeline.py, and wv_probes.py.

No live model call, no network, no real `claude` or `codex` process. Every test
imports each harness module directly, so a patch on a module reaches its callers.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_attempts, wv_capture
from evals.workflow_value import wv_run as run
from evals.workflow_value.wv_types import HarnessError
from tests.evals import workflow_value_run_support as support
from tests.evals.workflow_value_run_support import (
    CODEX,
    MODEL,
    TASKS,
    _assets,
)
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

clean_env = support.clean_env
provider = support.provider


def test_provider_needs_both_variables_and_strips_slash(monkeypatch: Json) -> None:
    with pytest.raises(HarnessError, match="ANTHROPIC_BASE_URL"):
        arms.provider()
    for url, key in [("", ""), ("https://p.test", ""), ("", "k")]:
        monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
        monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", key)
        with pytest.raises(HarnessError, match="ANTHROPIC_BASE_URL"):
            arms.provider()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    verify_equal(arms.provider(), ("https://p.test/api", "k"))


@pytest.mark.usefixtures("provider")
def test_claude_arms_differ_only_by_plugin_dir(tmp_path: Path) -> None:
    def make(arm: str, assets: Json = None) -> Json:
        assets = assets or _assets(tmp_path)
        return arms.claude_launch(arms.RunSpec(arm, MODEL, "high", "p", "s"), tmp_path, assets)

    base, aa, tool, lean = make("base"), make("aa"), make("toolkit"), make("lean")
    verify_equal(base.argv, aa.argv)
    verify("--plugin-dir" not in base.argv)
    verify_equal(base.stdin, "p")
    verify_equal(base.argv[base.argv.index("--model") + 1], MODEL)
    verify_equal(base.argv[base.argv.index("--effort") + 1], "high")
    verify_equal(tool.argv[2:4], ["--plugin-dir", str(tmp_path / "export/src/claude")])
    verify_equal(lean.argv[2:4], ["--plugin-dir", str(tmp_path / "lean/project-toolkit")])
    verify(tool.plugin_root == tool.argv[3] != lean.argv[3])
    verify(base.plugin_root is None)
    with pytest.raises(HarnessError, match="lean build"):
        make("lean", _assets(tmp_path, lean=False))


@pytest.mark.usefixtures("provider")
def test_env_allowlist_and_fresh_home(tmp_path: Path, monkeypatch: Json) -> None:
    for key, value in {"SECRET_CANARY": "1", "ANTHROPIC_API_KEY": "k", "TZ": "UTC"}.items():
        monkeypatch.setenv(key, value)
    spec = arms.RunSpec("base", MODEL, "h", "p", "ssh-cmd")
    launch = arms.claude_launch(spec, tmp_path, _assets(tmp_path))
    env, known = launch.env, "HOME PATH TERM NO_COLOR GH_CONFIG_DIR GH_PROMPT_DISABLED"
    known += " GIT_CONFIG_NOSYSTEM GIT_TERMINAL_PROMPT GIT_SSH_COMMAND CLAUDE_CONFIG_DIR"
    known += " ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN"
    known += " CLAUDE_CODE_SUBAGENT_MODEL ANTHROPIC_DEFAULT_HAIKU_MODEL"
    known += " ANTHROPIC_DEFAULT_SONNET_MODEL ANTHROPIC_DEFAULT_OPUS_MODEL"
    known += " LANG LC_ALL TZ SSL_CERT_FILE SSL_CERT_DIR UV_CACHE_DIR"
    verify(set(env) <= set(known.split()))
    verify("SECRET_CANARY" not in env)
    verify("ANTHROPIC_API_KEY" not in env)
    verify(env["HOME"] == str(tmp_path / "home") != os.environ["HOME"])
    verify_equal((env["TZ"], env["LANG"], env["GIT_SSH_COMMAND"]), ("UTC", "C.UTF-8", "ssh-cmd"))
    verify(env["PATH"].startswith(f"{tmp_path / 'bin'}{os.pathsep}{tmp_path / 'vbin'}"))


@pytest.mark.usefixtures("provider")
def test_codex_base_hides_the_key(tmp_path: Path, monkeypatch: Json) -> None:
    text = arms.codex_config(CODEX, "medium", "https://p.test")
    for want in (f'model = "{CODEX}"', 'model_reasoning_effort = "medium"'):
        verify(want in text)
    verify('base_url = "https://p.test/v1"' in text)
    verify('env_key = "WV_PROVIDER_KEY"' in text)
    monkeypatch.setattr(arms, "_run", lambda *_a, **_k: pytest.fail("base runs no setup"))
    out = arms.codex_launch(arms.RunSpec("base", CODEX, "m", "P", "s"), tmp_path, _assets(tmp_path))
    verify(
        "tok-secret-1" not in (tmp_path / "codex-home" / "config.toml").read_text(encoding="utf-8")
    )
    verify_equal(out.env["WV_PROVIDER_KEY"], "tok-secret-1")
    verify("ANTHROPIC_AUTH_TOKEN" not in out.env)
    verify(out.plugin_root is None)
    verify_equal(out.argv[-4:], ["-m", CODEX, "--", "P"])


@pytest.mark.usefixtures("provider")
def test_codex_toolkit_installs(tmp_path: Path, monkeypatch: Json) -> None:
    calls: list[list[str]] = []
    envs: list[dict[str, str]] = []

    def record(argv: list[str], **kw: Json) -> str:
        calls.append(argv)
        envs.append(kw["env"])
        return ""

    monkeypatch.setattr(arms, "_run", record)
    monkeypatch.setattr(arms, "jail_binds", lambda *_a: [])
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/bwrap")
    version = tmp_path / "codex-home/plugins/cache/ai-agents/project-toolkit/1.0.0"
    version.mkdir(parents=True)
    out = arms.codex_launch(
        arms.RunSpec("toolkit", CODEX, "m", "P", "s"), tmp_path, _assets(tmp_path)
    )
    inner = [
        ["codex", "plugin", "marketplace", "add", str(tmp_path / "export")],
        ["codex", "plugin", "add", "project-toolkit@ai-agents"],
        [sys.executable, "-I", str(version / "install_agents.py"), "--user"],
    ]
    verify_equal([argv[argv.index("--") + 1 :] for argv in calls], inner)
    for argv in calls:
        verify_equal(argv[0], "/usr/bin/bwrap")
        verify("--unshare-net" in argv[: argv.index("--")], "a setup step keeps the network")
    verify(all("WV_PROVIDER_KEY" not in env for env in envs), "a setup step holds the key")
    verify_equal(out.env["WV_PROVIDER_KEY"], "tok-secret-1")
    verify_equal(out.plugin_root, str(version))


@pytest.mark.usefixtures("provider")
def test_launch_rejects_lean_on_codex(tmp_path: Path) -> None:
    assets = _assets(tmp_path)
    aa, lean = (
        arms.RunSpec("aa", CODEX, "m", "p", "s"),
        arms.RunSpec("lean", CODEX, "m", "p", "s"),
    )
    verify_equal(arms.launch("codex", aa, tmp_path, assets).argv[0], "codex")
    with pytest.raises(HarnessError, match="not defined on codex"):
        arms.launch("codex", lean, tmp_path, assets)


def test_jail_wraps_argv_and_gh_launcher_is_executable(tmp_path: Path, monkeypatch: Json) -> None:
    inner = arms.Launch(["claude", "-p"], {"A": "1"}, "in", "/pl")
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    with pytest.raises(HarnessError, match="bwrap"):
        arms.jail(inner, tmp_path, [])
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/bwrap")
    root = str(tmp_path / "r")
    got = arms.jail(inner, tmp_path / "r", [Path("/opt/a")], tmp_path / "hm")
    verify_equal(got.argv[:4], ["/usr/bin/bwrap", "--ro-bind", "/", "/"])
    verify_equal(got.argv[got.argv.index("--bind") :][:3], ["--bind", root, root])
    verify_equal(got.argv[-5:], ["--chdir", f"{root}/work", "--", "claude", "-p"])
    verify_equal((got.env, got.stdin, got.plugin_root), ({"A": "1"}, "in", "/pl"))
    (tmp_path / "bin").mkdir()
    arms.write_gh_launcher(tmp_path, "/opt/py")
    verify_equal((tmp_path / "bin" / "gh").stat().st_mode & 0o111, 0o111)


def _plan(cfg: Doc, **over: Json) -> list[str]:
    base = {"fixtures": None, "tracks": None, "harness": None, "arms": None, "reps": None}
    args = argparse.Namespace(**{**base, **over})
    return [s.name() for s in run.plan_slots(args, cfg, TASKS)]


def test_plan_slots_cross_product_rotates_arm_order_between_tasks() -> None:
    cfg = {"reps": 1, "harnesses": {"claude": {"arms": ["base", "toolkit", "aa"]},
                                    "codex": {"arms": ["base", "aa"]}}}  # fmt: skip
    r1 = [
        ("claude", "base"),
        ("claude", "toolkit"),
        ("claude", "aa"),
        ("codex", "base"),
        ("codex", "aa"),
    ]
    r2 = [
        ("claude", "toolkit"),
        ("claude", "aa"),
        ("claude", "base"),
        ("codex", "aa"),
        ("codex", "base"),
    ]
    want = [f"{h}-{a}-f1-t-r{n}" for n, rows in ((1, r1), (2, r2)) for h, a in rows]
    verify_equal(_plan(cfg, fixtures=["f1"], tracks=["t"], reps=2), want)
    two = _plan(cfg, fixtures=["f1", "f2"], tracks=["t"], harness=["claude"], arms=["base", "aa"])
    verify_equal(two, [f"claude-{a}-{f}-t-r1" for f, a in
                   (("f1", "base"), ("f1", "aa"), ("f2", "aa"), ("f2", "base"))])  # fmt: skip


@pytest.mark.parametrize(
    ("facts", "asserts", "want"),
    [
        ({"served_models": [MODEL, "gpt-x"], "model_events": 2}, {}, "foreign model: ['gpt-x']"),
        ({"model_events": 1}, {"a": True, "b": False}, "arm assert failed: ['b']"),
        ({}, {}, "no model output"),
        ({"served_models": [MODEL], "model_events": 1, "completed": True}, {"a": True}, None),
        ({"model_events": 1, "error": "out of credits"}, {}, None),
    ],
)  # fmt: skip
def test_void_reason(facts: Doc, asserts: dict[str, bool], want: str | None) -> None:
    run_facts = wv_capture.RunFacts(harness="claude", **facts)
    verify_equal(wv_attempts.void_reason(run_facts, MODEL, asserts, None), want)


@pytest.mark.parametrize(
    ("recorded", "fake", "want"),
    [
        ([], ["x", "y", None], ([1, 2, 3], None)),
        ([], [None, "never"], ([1], None)),
        ([], ["a", "b", "c", "d"], ([1, 2, 3], "c")),
        ([None], ["never"], ([], None)),
        (["x"], [None], ([2], None)),
        (["x", "x", "x"], ["never"], ([], "x")),
    ],
)  # fmt: skip
def test_run_slot_attempts(
    tmp_path: Path,
    monkeypatch: Json,
    recorded: list[Json],
    fake: list[Json],
    want: tuple[list[int], str | None],
) -> None:
    slot, calls = run.Slot("claude", "base", "f", "t", 1), []
    for number, void in enumerate(recorded, 1):
        folder = tmp_path / f"{slot.name()}-a{number}"
        folder.mkdir()
        (folder / "record.json").write_text(
            json.dumps({"attempt": number, "void": void}), encoding="utf-8"
        )

    def run_attempt(_slot: Json, attempt: int, *_rest: Json) -> Doc:
        calls.append(attempt)
        (tmp_path / f"{slot.name()}-a{attempt}").mkdir()
        return {"run_id": "r", "void": fake[len(calls) - 1], "attempt": attempt,
                "timed_out": False, "elapsed_s": 1.0, "facts": {"tokens": None}}  # fmt: skip

    monkeypatch.setattr(run, "run_attempt", run_attempt)
    config = run.RunConfig({"max_attempts": 3, "max_infra_attempts": 10}, TASKS)
    got = run.run_slot(slot, config, _assets(tmp_path), tmp_path)
    verify_equal(calls, want[0])
    verify(got is not None)
    verify_equal((got or {}).get("void"), want[1])
