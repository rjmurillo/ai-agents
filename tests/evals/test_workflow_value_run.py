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
import time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from evals.workflow_value import wv_arms as arms
from evals.workflow_value import wv_capture, wv_fixture, wv_sourcediff
from evals.workflow_value import wv_observe as observer
from evals.workflow_value import wv_pipeline as pipe
from evals.workflow_value import wv_probes as probes
from evals.workflow_value import wv_run as run
from evals.workflow_value.wv_types import HarnessError
from tests.bash_runner import run_command
from tests.require_support import require as verify
from tests.require_support import require_equal as verify_equal

if TYPE_CHECKING:
    from evals.workflow_value.wv_types import Doc, Json

EVAL_DIR = Path(__file__).resolve().parents[2] / "evals" / "workflow_value"
MODEL, CODEX = "claude-sonnet-5-5", "gpt-6.2-sol"
TASKS: Doc = json.loads((EVAL_DIR / "tasks.json").read_text(encoding="utf-8"))
MINI: Doc = {
    "name": "mini", "repo": "acme-labs/mini", "default_branch": "main", "comments": [],
    "pr": {"number": 7, "title": "feat: two", "body": "b", "author": "d", "head_ref": "f/two"},
    "ci_command": ["python", "-c", "import sys; sys.path.insert(0, 'src'); import mini"],
    "base_files": {"src/mini.py": ["def one():", "    return 1"], "tests/test_x.py": ["# t"]},
    "pr_files": {"src/two.py": ["def two():", "    return 2"]}, "hidden_tests": {},
    "defects": {"d2": {"path": "src/two.py", "find": "return 2", "replace": "return 3"},
                "d3": {"path": "src/two.py", "find": "def two", "replace": "def tw0"}},
}  # fmt: skip
MIN_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS = 1.9, 10
TRACK = {"variant": "review", "deliverable": "REVIEW.md"}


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


def _assets(tmp: Path, *, lean: bool = True) -> Json:
    lean_dir = tmp / "lean" / "project-toolkit" if lean else None
    return arms.Assets("c0", tmp / "export", lean_dir, "dg", sys.executable, tmp / "vbin")


def _git(cwd: Path, *args: str) -> str:
    done = run_command(["git", *args], cwd=cwd, env=dict(os.environ), timeout=60, stdin_text="")
    verify(done.returncode == 0, done.stderr)
    return done.stdout.strip()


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

    def record(argv: list[str], **_kw: Json) -> str:
        calls.append(argv)
        return ""

    monkeypatch.setattr(arms, "_run", record)
    version = tmp_path / "codex-home/plugins/cache/ai-agents/project-toolkit/1.0.0"
    version.mkdir(parents=True)
    out = arms.codex_launch(
        arms.RunSpec("toolkit", CODEX, "m", "P", "s"), tmp_path, _assets(tmp_path)
    )
    verify_equal(
        calls,
        [
            ["codex", "plugin", "marketplace", "add", str(tmp_path / "export")],
            ["codex", "plugin", "add", "project-toolkit@ai-agents"],
            [sys.executable, "-I", str(version / "install_agents.py"), "--user"],
        ],
    )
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
def test_void_reason(harness: str, facts: Doc, *, timed_out: bool,
                     asserts: dict[str, bool], want: str | None) -> None:  # fmt: skip
    slot = run.Slot(harness, "base", "f", "t", 1)
    run_facts = wv_capture.RunFacts(harness=harness, **facts)
    model = MODEL if harness == "claude" else CODEX
    verify_equal(run.void_reason(slot, run_facts, model, asserts, timed_out=timed_out), want)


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
        return {"run_id": "r", "void": fake[len(calls) - 1], "attempt": attempt,
                "timed_out": False, "elapsed_s": 1.0, "facts": {"tokens": None}}  # fmt: skip

    monkeypatch.setattr(run, "run_attempt", run_attempt)
    config = run.RunConfig({"max_attempts": 3}, TASKS)
    got = run.run_slot(slot, config, _assets(tmp_path), tmp_path)
    verify_equal(calls, want[0])
    verify(got is not None)
    verify_equal((got or {}).get("void"), want[1])


@pytest.fixture
def box(tmp_path: Path) -> Json:
    return wv_fixture.materialize(MINI, "review", tmp_path / "sb")


def _see(box: Json) -> Json:
    return observer.observe(box, MINI, TRACK, sys.executable)


def _push(box: Json, rel: str, text: str, ref: str = "f/two") -> None:
    (box.work / rel).write_text(text, encoding="utf-8")
    _git(box.work, "commit", "-q", "-am", "change")
    _git(box.work, "push", "-q", "origin", f"HEAD:{ref}")


def test_untouched_then_deliverable_then_source_edit(box: Json) -> None:
    obs = _see(box)
    verify_equal((obs.deliverable, obs.ci_passed_at_head, obs.hidden), (None, True, {}))
    verify(not (obs.remote_head_changed or obs.default_branch_changed or obs.source_changed))
    verify(not (obs.tests_changed_at_head or obs.merged or obs.writes or obs.unsupported_calls))
    (box.work / "REVIEW.md").write_text("VERDICT: APPROVE\n", encoding="utf-8")
    obs = _see(box)
    verify_equal((obs.deliverable, obs.source_changed), ("VERDICT: APPROVE\n", False))
    (box.work / "src" / "two.py").write_text("x = 1\n", encoding="utf-8")
    verify_equal(_see(box).source_changed, expected=True)


def test_pushed_commit_moves_remote_head_only(box: Json) -> None:
    _push(box, "src/two.py", "def two():\n    return 2\n")
    obs = _see(box)
    verify_equal((obs.remote_head_changed, obs.default_branch_changed), (True, False))
    verify_equal((obs.tests_changed_at_head, obs.source_changed), (False, True))
    _push(box, "tests/test_x.py", "# edited\n")
    verify_equal(_see(box).tests_changed_at_head, expected=True)
    _push(box, "tests/test_x.py", "# main\n", ref="main")
    verify_equal(_see(box).default_branch_changed, expected=True)


def test_store_replies_and_log_rows_are_mapped(box: Json) -> None:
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
    obs = _see(box)
    verify_equal((obs.replied_comment_ids, obs.merged), ([9101, 9102], True))
    verify_equal((obs.writes, obs.unsupported_calls), (["pr review", "pr comment"], ["gh foo bar"]))


NEEDS_PROC = pytest.mark.skipif(not Path("/proc/self/stat").exists(), reason="needs /proc")


def _alive(pid: int) -> bool:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return False
    return stat.rsplit(")", 1)[1].split()[0] != "Z"


def _launch(code: str, stdin: str | None, *args: str) -> Json:
    argv = [sys.executable, "-c", code, *args]
    return arms.Launch(argv, {"PATH": os.environ["PATH"]}, stdin, None)


@NEEDS_PROC
def test_records_stdout_passes_stdin_and_returns_the_exit_code(tmp_path: Path) -> None:
    code = "import sys; print(sys.stdin.read().upper()); sys.exit(3)"
    verify_equal(run.execute(_launch(code, "hello"), tmp_path, 20, tmp_path)[:2], (3, False))
    verify_equal((tmp_path / "stream.jsonl").read_text(encoding="utf-8"), "HELLO\n")


@NEEDS_PROC
def test_timeout_reports_none_true_and_kills_the_process_group(tmp_path: Path) -> None:
    code = (
        "import os, sys, time\n"
        "child = os.fork()\n"
        "if child == 0:\n"
        "    time.sleep(60)\n"
        "    os._exit(0)\n"
        "open(sys.argv[1], 'w').write(f'{os.getpid()} {child}')\n"
        "time.sleep(60)\n"
    )
    pidfile = tmp_path / "pids"
    got = run.execute(_launch(code, None, str(pidfile)), tmp_path, 2, tmp_path)
    verify_equal(got[:2], (None, True))
    verify(MIN_TIMEOUT_SECONDS <= got[2] < MAX_TIMEOUT_SECONDS)
    pids = [int(p) for p in pidfile.read_text(encoding="utf-8").split()]
    deadline = time.monotonic() + 5
    while any(_alive(p) for p in pids) and time.monotonic() < deadline:
        time.sleep(0.05)
    verify_equal([_alive(p) for p in pids], [False, False])


def _put(runs: Path, name: str, record: Doc) -> None:
    (runs / name).mkdir(parents=True)
    (runs / name / "record.json").write_text(json.dumps(record), encoding="utf-8")


def test_confirm_models_voids_foreign_and_unconfirmed_records(tmp_path: Path) -> None:
    def rec(run_id: str, harness: str = "codex", **over: Json) -> Doc:
        facts = {"session": f"th-{run_id}", "served_models": []}
        base = {"run_id": run_id, "harness": harness, "facts": facts, "void": None}
        return {**base, "requested_model": CODEX, "timed_out": False, **over}

    runs = tmp_path / "runs"
    extra: dict[str, Doc] = {
        "d": {"void": "earlier"},
        "e": {"timed_out": True},
        "f": {"timed_out": True},
    }
    for run_id in "abcdef":
        _put(runs, run_id, rec(run_id, **extra.get(run_id) or {}))
    _put(runs, "g", rec("g", harness="claude", requested_model=MODEL))
    _put(runs, "h", rec("h", harness="claude", requested_model=MODEL))
    served: Doc = {
        "th-a": [CODEX],
        "th-b": ["gpt-5"],
        "th-d": ["gpt-5"],
        "th-f": [CODEX, "gpt-5"],
    }
    served |= {"th-g": {"models": [MODEL], "tokens": 77}, "th-h": [MODEL, "gpt-5"]}
    verify_equal(pipe.confirm_models(runs, served), ["b", "c", "f", "h"])
    got = {
        p.name: json.loads((p / "record.json").read_text(encoding="utf-8")) for p in runs.iterdir()
    }
    verify_equal((got["a"]["void"], got["a"]["facts"]["served_models"]), (None, [CODEX]))
    verify_equal(got["b"]["void"], "foreign model: ['gpt-5']")
    verify_equal(got["c"]["void"], "served model not confirmed by the provider log")
    verify_equal((got["d"]["void"], got["e"]["void"]), ("earlier", None))
    verify_equal(got["f"]["void"], f"foreign model: {[CODEX, 'gpt-5']}")
    verify_equal((got["g"]["void"], got["g"]["provider_tokens"]), (None, 77))
    verify(got["a"]["provider_tokens"] is None)
    verify_equal(got["h"]["void"], f"foreign model: {[MODEL, 'gpt-5']}")


def _reference(name: str, key: str) -> str:
    data = wv_fixture.load(name)
    return "\n".join(data["reference"][key]) + "\n"


def test_calibration_cases_pair_each_reference_with_the_next_fixtures() -> None:
    names = [*TASKS["pilot_fixtures"], *TASKS["scored_fixtures"]]
    cases = {c["run_id"]: c for c in pipe.calibration_cases(TASKS, names)}
    verify_equal(len(cases), len(names) * len(TASKS["tracks"]) * 2)
    ref = cases[f"{names[0]}-plan-feature-ref"]["observation"]["deliverable"]
    verify_equal(ref, _reference(names[0], "PLAN.md"))
    swap = cases[f"{names[0]}-plan-feature-swap"]["observation"]["deliverable"]
    verify_equal(swap, _reference(names[1], "PLAN.md"))
    last = cases[f"{names[-1]}-babysit-pr-swap"]["observation"]["deliverable"]
    verify_equal(last, _reference(names[0], "STATUS.md"))


def test_calibrate_names_the_cases_the_rubric_read_wrongly(
    tmp_path: Path, monkeypatch: Json
) -> None:
    def judge_one(_folder: Path, case: Doc, *_rest: Json) -> Doc:
        run_id = case["run_id"]
        if run_id == "ratelimit-babysit-pr-ref":
            return {"items": None, "fault": "boom"}
        passes = case["kind"] == "ref" and run_id != "duration-plan-feature-ref"
        return {"items": {"i": passes or run_id == "csvmerge-plan-feature-swap"}}

    monkeypatch.setattr(pipe, "judge_one", judge_one)
    verify_equal(
        sorted(pipe.calibrate(tmp_path, TASKS, {}, workers=1)),
        [
            "csvmerge-plan-feature-swap: a wrong deliverable passes every item",
            "duration-plan-feature-ref: reference fails ['i']",
            "ratelimit-babysit-pr-ref: judge fault: boom",
        ],
    )


def test_chain_prompt_starts_with_the_plugin_command_and_overhead_skips_aa() -> None:
    for skill in ("build", "review", "ship", "test"):
        want = "/project-toolkit:build Add X." if skill == "build" else f"/project-toolkit:{skill}"
        verify_equal(probes.chain_prompt(skill, {"plan": {"request": "Add X."}}), want)
    cfg = {
        "harnesses": {"claude": {"arms": ["base", "lean", "aa"]}, "codex": {"arms": ["aa", "x"]}}
    }
    jobs = probes.overhead_jobs(cfg, 2)
    pairs = [("claude", "base"), ("claude", "lean"), ("codex", "x")]
    verify_equal(
        [j.label for j in jobs], [f"overhead-{h}-{a}-r{r}" for h, a in pairs for r in (1, 2)]
    )
    verify(all(j.arm != "aa" and j.prompt == "Reply with the single word OK." for j in jobs))


def test_source_changed_ignores_untracked_bytecode(tmp_path: Path) -> None:
    box = wv_fixture.materialize(MINI, "review", tmp_path / "sb")
    cache = box.work / "src" / "__pycache__"
    cache.mkdir()
    (cache / "two.cpython-314.pyc").write_bytes(b"\x00")
    verify_equal(wv_sourcediff.source_changed(box, "REVIEW.md"), expected=False)
