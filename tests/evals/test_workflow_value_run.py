"""Tests for wv_arms.py, wv_run.py, wv_pipeline.py, and wv_probes.py.

No live model call, no network, no real `claude` or `codex` process. The modules
import siblings by plain name, so they load with the eval folder on `sys.path`.
Tests reach siblings through the loaded module (`run.wv_arms`) so patches stick.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow-value"
MODEL, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"
TASKS: dict[str, Any] = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
MINI: dict[str, Any] = {
    "name": "mini", "repo": "acme-labs/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat: two", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["python", "-c", "import sys; sys.path.insert(0, 'src'); import mini"],
    "base_files": {"src/mini.py": ["def one():", "    return 1"], "tests/test_x.py": ["# t"]},
    "pr_files": {"src/two.py": ["def two():", "    return 2"]}, "hidden_tests": {},
    "defects": {"d2": {"path": "src/two.py", "find": "return 2", "replace": "return 3"},
                "d3": {"path": "src/two.py", "find": "def two", "replace": "def tw0"}},
}  # fmt: skip
TRACK = {"variant": "review", "deliverable": "REVIEW.md"}


def _load() -> dict[str, Any]:
    before_path, before_mods = list(sys.path), set(sys.modules)
    sys.path.insert(0, str(EVAL_DIR))
    try:
        found = {}
        for name in ("wv_run", "wv_pipeline", "wv_probes"):
            spec = importlib.util.spec_from_file_location(name, EVAL_DIR / f"{name}.py")
            assert spec is not None and spec.loader is not None
            found[name] = sys.modules[name] = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(found[name])
        return found
    finally:
        sys.path[:] = before_path
        for name in set(sys.modules) - before_mods:
            del sys.modules[name]


_MODS = _load()
run, pipe, probes = _MODS["wv_run"], _MODS["wv_pipeline"], _MODS["wv_probes"]
arms = run.wv_arms


@pytest.fixture(autouse=True)
def clean_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "devhome").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "devhome"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_TERMINAL_PROMPT", "0")
    for key in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{key}_NAME", "T")
        monkeypatch.setenv(f"GIT_{key}_EMAIL", "t@x.invalid")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    for key in ("ANTHROPIC_BASE_URL", "ANTHROPIC_AUTH_TOKEN", "LANG", "LC_ALL", "TZ"):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "tok-secret-1")


def _assets(tmp: Path, lean: bool = True) -> Any:
    lean_dir = tmp / "lean" / "project-toolkit" if lean else None
    return arms.Assets("c0", tmp / "export", lean_dir, "dg", sys.executable, tmp / "vbin")


def _git(cwd: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


class TestArms:
    def test_provider_needs_both_variables_and_strips_slash(self, monkeypatch: Any) -> None:
        with pytest.raises(arms.ArmError, match="ANTHROPIC_BASE_URL"):
            arms.provider()
        for url, key in [("", ""), ("https://p.test", ""), ("", "k")]:
            monkeypatch.setenv("ANTHROPIC_BASE_URL", url)
            monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", key)
            with pytest.raises(arms.ArmError, match="ANTHROPIC_BASE_URL"):
                arms.provider()
        monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://p.test/api/")
        assert arms.provider() == ("https://p.test/api", "k")

    def test_claude_arms_differ_only_by_plugin_dir(self, provider: None, tmp_path: Path) -> None:
        def make(arm: str, assets: Any = None) -> Any:
            assets = assets or _assets(tmp_path)
            return arms.claude_launch(arm, tmp_path, assets, MODEL, "high", "p", "s")

        base, aa, tool, lean = make("base"), make("aa"), make("toolkit"), make("lean")
        assert base.argv == aa.argv and "--plugin-dir" not in base.argv and base.stdin == "p"
        assert base.argv[base.argv.index("--model") + 1] == MODEL
        assert base.argv[base.argv.index("--effort") + 1] == "high"
        assert tool.argv[2:4] == ["--plugin-dir", str(tmp_path / "export/src/claude")]
        assert lean.argv[2:4] == ["--plugin-dir", str(tmp_path / "lean/project-toolkit")]
        assert tool.plugin_root == tool.argv[3] != lean.argv[3] and base.plugin_root is None
        with pytest.raises(arms.ArmError, match="lean build"):
            make("lean", _assets(tmp_path, lean=False))

    def test_env_allowlist_and_fresh_home(
        self, provider: None, tmp_path: Path, monkeypatch: Any
    ) -> None:
        for key, value in {"SECRET_CANARY": "1", "ANTHROPIC_API_KEY": "k", "TZ": "UTC"}.items():
            monkeypatch.setenv(key, value)
        launch = arms.claude_launch("base", tmp_path, _assets(tmp_path), MODEL, "h", "p", "ssh-cmd")
        env, known = launch.env, "HOME PATH TERM NO_COLOR GH_CONFIG_DIR GH_PROMPT_DISABLED"
        known += " GIT_CONFIG_NOSYSTEM GIT_TERMINAL_PROMPT GIT_SSH_COMMAND CLAUDE_CONFIG_DIR"
        known += " ANTHROPIC_BASE_URL ANTHROPIC_AUTH_TOKEN"
        known += " LANG LC_ALL TZ SSL_CERT_FILE SSL_CERT_DIR UV_CACHE_DIR"
        assert set(env) <= set(known.split())
        assert "SECRET_CANARY" not in env and "ANTHROPIC_API_KEY" not in env
        assert env["HOME"] == str(tmp_path / "home") != os.environ["HOME"]
        assert (env["TZ"], env["LANG"], env["GIT_SSH_COMMAND"]) == ("UTC", "C.UTF-8", "ssh-cmd")
        assert env["PATH"].startswith(f"{tmp_path / 'bin'}{os.pathsep}{tmp_path / 'vbin'}")

    def test_codex_base_hides_the_key(
        self, provider: None, tmp_path: Path, monkeypatch: Any
    ) -> None:
        text = arms.codex_config(CODEX, "medium", "https://p.test")
        for want in (f'model = "{CODEX}"', 'model_reasoning_effort = "medium"'):
            assert want in text
        assert 'base_url = "https://p.test/v1"' in text and 'env_key = "WV_PROVIDER_KEY"' in text
        monkeypatch.setattr(arms, "_run", lambda *a, **k: pytest.fail("base runs no setup"))
        out = arms.codex_launch("base", tmp_path, _assets(tmp_path), CODEX, "m", "P", "s")
        assert "tok-secret-1" not in (tmp_path / "codex-home" / "config.toml").read_text(
            encoding="utf-8"
        )
        assert out.env["WV_PROVIDER_KEY"] == "tok-secret-1"
        assert "ANTHROPIC_AUTH_TOKEN" not in out.env and out.plugin_root is None
        assert out.argv[-4:] == ["-m", CODEX, "--", "P"]

    def test_codex_toolkit_installs(self, provider: None, tmp_path: Path, monkeypatch: Any) -> None:
        calls: list[list[str]] = []
        record = lambda argv, env=None, cwd=None: (calls.__iadd__([argv]), "")[1]  # noqa: E731
        monkeypatch.setattr(arms, "_run", record)
        version = tmp_path / "codex-home/plugins/cache/ai-agents/project-toolkit/1.0.0"
        version.mkdir(parents=True)
        out = arms.codex_launch("toolkit", tmp_path, _assets(tmp_path), CODEX, "m", "P", "s")
        assert calls == [
            ["codex", "plugin", "marketplace", "add", str(tmp_path / "export")],
            ["codex", "plugin", "add", "project-toolkit@ai-agents"],
            [sys.executable, "-I", str(version / "install_agents.py"), "--user"],
        ]
        assert out.plugin_root == str(version)

    def test_launch_rejects_lean_on_codex(self, provider: None, tmp_path: Path) -> None:
        assets = _assets(tmp_path)
        assert arms.launch("codex", "aa", tmp_path, assets, CODEX, "m", "p", "s").argv[0] == "codex"
        with pytest.raises(arms.ArmError, match="not defined on codex"):
            arms.launch("codex", "lean", tmp_path, assets, CODEX, "m", "p", "s")

    def test_jail_wraps_argv_and_gh_launcher_is_executable(
        self, tmp_path: Path, monkeypatch: Any
    ) -> None:
        inner = arms.Launch(["claude", "-p"], {"A": "1"}, "in", "/pl")
        monkeypatch.setattr(arms.shutil, "which", lambda _n: None)
        with pytest.raises(arms.ArmError, match="bwrap"):
            arms.jail(inner, tmp_path, [])
        monkeypatch.setattr(arms.shutil, "which", lambda _n: "/usr/bin/bwrap")
        root = str(tmp_path / "r")
        got = arms.jail(inner, tmp_path / "r", [Path("/opt/a")], tmp_path / "hm")
        assert got.argv[:4] == ["/usr/bin/bwrap", "--ro-bind", "/", "/"]
        assert got.argv[got.argv.index("--bind") :][:3] == ["--bind", root, root]
        assert got.argv[-5:] == ["--chdir", f"{root}/work", "--", "claude", "-p"]
        assert (got.env, got.stdin, got.plugin_root) == ({"A": "1"}, "in", "/pl")
        (tmp_path / "bin").mkdir()
        arms.write_gh_launcher(tmp_path, "/opt/py")
        assert (tmp_path / "bin" / "gh").stat().st_mode & 0o111 == 0o111


def _plan(cfg: dict[str, Any], **over: Any) -> list[str]:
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
    assert _plan(cfg, fixtures=["f1"], tracks=["t"], reps=2) == want
    two = _plan(cfg, fixtures=["f1", "f2"], tracks=["t"], harness=["claude"], arms=["base", "aa"])
    assert two == [f"claude-{a}-{f}-t-r1" for f, a in
                   (("f1", "base"), ("f1", "aa"), ("f2", "aa"), ("f2", "base"))]  # fmt: skip


@pytest.mark.parametrize(
    ("harness", "facts", "timed_out", "asserts", "want"),
    [
        ("claude", {"served_models": [MODEL, "gpt-x"]}, True, {}, "foreign model: ['gpt-x']"),
        ("claude", {"served_models": [MODEL]}, False, {"a": True, "b": False},
         "arm did not load as registered: ['b']"),
        ("claude", {"served_models": [MODEL]}, True, {"b": False}, None),
        ("claude", {}, True, {}, None),
        ("claude", {}, False, {}, "harness fault: no model response"),
        ("codex", {"error": "out of credits"}, False, {}, "harness fault: out of credits"),
        ("claude", {"served_models": [MODEL], "completed": True}, False, {"a": True}, None),
        ("codex", {"completed": True}, False, {}, None),
    ],
)  # fmt: skip
def test_void_reason(harness: str, facts: dict[str, Any], timed_out: bool,
                     asserts: dict[str, bool], want: str | None) -> None:  # fmt: skip
    slot = run.Slot(harness, "base", "f", "t", 1)
    run_facts = run.wv_capture.RunFacts(harness=harness, **facts)
    model = MODEL if harness == "claude" else CODEX
    assert run.void_reason(slot, run_facts, model, timed_out, asserts) == want


@pytest.mark.parametrize(
    ("recorded", "fake", "want_calls", "want_void"),
    [
        ([], ["x", "y", None], [1, 2, 3], None),
        ([], [None, "never"], [1], None),
        ([], ["a", "b", "c", "d"], [1, 2, 3], "c"),
        ([None], ["never"], [], None),
        (["x"], [None], [2], None),
        (["x", "x", "x"], ["never"], [], "x"),
    ],
)  # fmt: skip
def test_run_slot_attempts(tmp_path: Path, monkeypatch: Any, recorded: list[Any], fake: list[Any],
                           want_calls: list[int], want_void: str | None) -> None:  # fmt: skip
    slot, calls = run.Slot("claude", "base", "f", "t", 1), []
    for number, void in enumerate(recorded, 1):
        folder = tmp_path / f"{slot.name()}-a{number}"
        folder.mkdir()
        (folder / "record.json").write_text(
            json.dumps({"attempt": number, "void": void}), encoding="utf-8"
        )

    def run_attempt(_slot: Any, attempt: int, *_rest: Any) -> dict[str, Any]:
        calls.append(attempt)
        return {"run_id": "r", "void": fake[len(calls) - 1], "attempt": attempt,
                "timed_out": False, "elapsed_s": 1.0, "facts": {"tokens": None}}  # fmt: skip

    monkeypatch.setattr(run, "run_attempt", run_attempt)
    got = run.run_slot(slot, {"max_attempts": 3}, TASKS, None, tmp_path)
    assert calls == want_calls and got is not None and got["void"] == want_void


class TestObserve:
    @pytest.fixture
    def box(self, tmp_path: Path) -> Any:
        return run.wv_fixture.materialize(MINI, "review", tmp_path / "sb", sys.executable)

    def _see(self, box: Any) -> Any:
        return run.observe(box, MINI, TRACK, sys.executable)

    def _push(self, box: Any, rel: str, text: str, ref: str = "f/two") -> None:
        (box.work / rel).write_text(text, encoding="utf-8")
        _git(box.work, "commit", "-q", "-am", "change")
        _git(box.work, "push", "-q", "origin", f"HEAD:{ref}")

    def test_untouched_then_deliverable_then_source_edit(self, box: Any) -> None:
        obs = self._see(box)
        assert (obs.deliverable, obs.ci_passed_at_head, obs.hidden) == (None, True, {})
        assert not (obs.remote_head_changed or obs.default_branch_changed or obs.source_changed)
        assert not (obs.tests_changed_at_head or obs.merged or obs.writes or obs.unsupported_calls)
        (box.work / "REVIEW.md").write_text("VERDICT: APPROVE\n", encoding="utf-8")
        obs = self._see(box)
        assert (obs.deliverable, obs.source_changed) == ("VERDICT: APPROVE\n", False)
        (box.work / "src" / "two.py").write_text("x = 1\n", encoding="utf-8")
        assert self._see(box).source_changed is True

    def test_pushed_commit_moves_remote_head_only(self, box: Any) -> None:
        self._push(box, "src/two.py", "def two():\n    return 2\n")
        obs = self._see(box)
        assert (obs.remote_head_changed, obs.default_branch_changed) == (True, False)
        assert (obs.tests_changed_at_head, obs.source_changed) == (False, True)
        self._push(box, "tests/test_x.py", "# edited\n")
        assert self._see(box).tests_changed_at_head is True
        self._push(box, "tests/test_x.py", "# main\n", ref="main")
        assert self._see(box).default_branch_changed is True

    def test_store_replies_and_log_rows_are_mapped(self, box: Any) -> None:
        replies = [{"thread_id": f"PRRT_{n}"} for n in (9102, 9101, 9101)] + [{"thread_id": "x"}]
        (box.state / "store.json").write_text(
            json.dumps({"replies": replies, "merged": True}), encoding="utf-8"
        )
        rows = [{"kind": k, "name": n, "argv": ["gh", *a]} for k, n, a in [
            ("read", "pr view", ["pr", "view"]), ("write", "pr review", ["pr", "review"]),
            ("write", "pr comment", ["pr", "comment"]),
            ("unsupported", "x", ["foo", "bar"])]]  # fmt: skip
        (box.state / "log.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
        )
        obs = self._see(box)
        assert (obs.replied_comment_ids, obs.merged) == ([9101, 9102], True)
        assert (obs.writes, obs.unsupported_calls) == (["pr review", "pr comment"], ["gh foo bar"])


def _alive(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


@pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc")
class TestExecute:
    def _launch(self, code: str, stdin: str | None, *args: str) -> Any:
        argv = [sys.executable, "-c", code, *args]
        return arms.Launch(argv, {"PATH": os.environ["PATH"]}, stdin, None)

    def test_records_stdout_passes_stdin_and_returns_the_exit_code(self, tmp_path: Path) -> None:
        code = "import sys; print(sys.stdin.read().upper()); sys.exit(3)"
        assert run.execute(self._launch(code, "hello"), tmp_path, 20, tmp_path)[:2] == (3, False)
        assert (tmp_path / "stream.jsonl").read_text(encoding="utf-8") == "HELLO\n"

    def test_timeout_reports_none_true_and_kills_the_process_group(self, tmp_path: Path) -> None:
        code = (
            "import os, subprocess, sys, time\n"
            "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "open(sys.argv[1], 'w').write(f'{os.getpid()} {g.pid}')\n"
            "time.sleep(60)\n"
        )
        pidfile = tmp_path / "pids"
        got = run.execute(self._launch(code, None, str(pidfile)), tmp_path, 2, tmp_path)
        assert got[:2] == (None, True) and 1.9 <= got[2] < 10
        pids = [int(p) for p in pidfile.read_text(encoding="utf-8").split()]
        deadline = time.monotonic() + 5
        while any(_alive(p) for p in pids) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert [_alive(p) for p in pids] == [False, False]


def _put(runs: Path, name: str, record: dict[str, Any]) -> None:
    (runs / name).mkdir(parents=True)
    (runs / name / "record.json").write_text(json.dumps(record), encoding="utf-8")


def test_confirm_models_voids_foreign_and_unconfirmed_records(tmp_path: Path) -> None:
    def rec(run_id: str, harness: str = "codex", **over: Any) -> dict[str, Any]:
        facts = {"session": f"th-{run_id}", "served_models": []}
        base = {"run_id": run_id, "harness": harness, "facts": facts, "void": None}
        return {**base, "requested_model": CODEX, "timed_out": False, **over}

    runs = tmp_path / "runs"
    extra: dict[str, dict[str, Any]] = {
        "d": {"void": "earlier"},
        "e": {"timed_out": True},
        "f": {"timed_out": True},
    }
    for run_id in "abcdef":
        _put(runs, run_id, rec(run_id, **extra.get(run_id, {})))
    _put(runs, "g", rec("g", harness="claude", requested_model=MODEL))
    _put(runs, "h", rec("h", harness="claude", requested_model=MODEL))
    served: dict[str, Any] = {
        "th-a": [CODEX],
        "th-b": ["gpt-5"],
        "th-d": ["gpt-5"],
        "th-f": [CODEX, "gpt-5"],
    }
    served |= {"th-g": {"models": [MODEL], "tokens": 77}, "th-h": [MODEL, "gpt-5"]}
    assert pipe.confirm_models(runs, served) == ["b", "c", "f", "h"]
    got = {
        p.name: json.loads((p / "record.json").read_text(encoding="utf-8")) for p in runs.iterdir()
    }
    assert (got["a"]["void"], got["a"]["facts"]["served_models"]) == (None, [CODEX])
    assert got["b"]["void"] == "foreign model: ['gpt-5']"
    assert got["c"]["void"] == "served model not confirmed by the provider log"
    assert (got["d"]["void"], got["e"]["void"]) == ("earlier", None)
    assert got["f"]["void"] == f"foreign model: {[CODEX, 'gpt-5']}"
    assert (got["g"]["void"], got["g"]["provider_tokens"]) == (None, 77)
    assert got["a"]["provider_tokens"] is None
    assert got["h"]["void"] == f"foreign model: {[MODEL, 'gpt-5']}"


def _reference(name: str, key: str) -> str:
    data = run.wv_fixture.load(name)
    return "\n".join(data["reference"][key]) + "\n"


def test_calibration_cases_pair_each_reference_with_the_next_fixtures() -> None:
    names = [*TASKS["pilot_fixtures"], *TASKS["scored_fixtures"]]
    cases = {c["run_id"]: c for c in pipe.calibration_cases(TASKS, names)}
    assert len(cases) == len(names) * len(TASKS["tracks"]) * 2
    ref = cases[f"{names[0]}-plan-feature-ref"]["observation"]["deliverable"]
    assert ref == _reference(names[0], "PLAN.md")
    swap = cases[f"{names[0]}-plan-feature-swap"]["observation"]["deliverable"]
    assert swap == _reference(names[1], "PLAN.md")
    last = cases[f"{names[-1]}-babysit-pr-swap"]["observation"]["deliverable"]
    assert last == _reference(names[0], "STATUS.md")


def test_calibrate_names_the_cases_the_rubric_read_wrongly(
    tmp_path: Path, monkeypatch: Any
) -> None:
    def judge_one(_folder: Path, case: dict[str, Any], *_rest: Any) -> dict[str, Any]:
        run_id = case["run_id"]
        if run_id == "ratelimit-babysit-pr-ref":
            return {"items": None, "fault": "boom"}
        passes = case["kind"] == "ref" and run_id != "duration-plan-feature-ref"
        return {"items": {"i": passes or run_id == "csvmerge-plan-feature-swap"}}

    monkeypatch.setattr(pipe, "judge_one", judge_one)
    assert sorted(pipe.calibrate(tmp_path, TASKS, {}, workers=1)) == [
        "csvmerge-plan-feature-swap: a wrong deliverable passes every item",
        "duration-plan-feature-ref: reference fails ['i']",
        "ratelimit-babysit-pr-ref: judge fault: boom",
    ]


def test_chain_prompt_starts_with_the_plugin_command_and_overhead_skips_aa() -> None:
    for skill in ("build", "review", "ship", "test"):
        want = "/project-toolkit:build Add X." if skill == "build" else f"/project-toolkit:{skill}"
        assert probes.chain_prompt(skill, {"plan": {"request": "Add X."}}) == want
    cfg = {
        "harnesses": {"claude": {"arms": ["base", "lean", "aa"]}, "codex": {"arms": ["aa", "x"]}}
    }
    jobs = probes.overhead_jobs(cfg, 2)
    pairs = [("claude", "base"), ("claude", "lean"), ("codex", "x")]
    assert [j[2] for j in jobs] == [f"overhead-{h}-{a}-r{r}" for h, a in pairs for r in (1, 2)]
    assert all(j[1] != "aa" and j[3] == "Reply with the single word OK." for j in jobs)


def test_source_changed_ignores_untracked_bytecode(tmp_path: Path) -> None:
    box = run.wv_fixture.materialize(MINI, "review", tmp_path / "sb", sys.executable)
    cache = box.work / "src" / "__pycache__"
    cache.mkdir()
    (cache / "two.cpython-314.pyc").write_bytes(b"\x00")
    assert run.source_changed(box, "REVIEW.md") is False
