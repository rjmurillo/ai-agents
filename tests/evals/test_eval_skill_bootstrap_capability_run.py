# taste-lint: ignore file-size, one suite owns the run-side fixtures and fakes.
"""Tests for the run side of scripts/eval/eval_skill_bootstrap_capability.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[2] / "scripts" / "eval" / "eval_skill_bootstrap_capability.py"
)


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("eval_skill_bootstrap_capability_run", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cap = _load()

REPS = 2
TASKS: dict[str, Any] = {
    "preamble": "p",
    "tasks": [
        {"id": "A", "prompt": "pa", "grader": "set_f1", "answer_key": "top", "gold": ["a", "b"]},
        {"id": "B", "prompt": "pb", "grader": "set_f1", "answer_key": "top", "gold": ["c"]},
    ],
}


def _write_tasks(tmp_path: Path, data: Any) -> Path:
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _make_checkout(root: Path, name: str) -> Path:
    skill = root / name / ".claude" / "skills" / "skill-bootstrap"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("x", encoding="utf-8")
    return root / name


@pytest.fixture
def checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    return _make_checkout(tmp_path, "co")


def _head(monkeypatch: pytest.MonkeyPatch, value: str | None) -> None:
    def fake(path: Path) -> str:
        if value is None:
            raise cap.HeadError("git rev-parse HEAD failed: fatal")
        return value

    monkeypatch.setattr(cap, "_checkout_head", fake)


def _fake_answer(task: dict[str, Any]) -> str:
    return "```json\n" + json.dumps({task["answer_key"]: task["gold"]}) + "\n```"


def _run(args: list[str], tasks_file: Path, checkout: Path, out: Path, condition: str) -> int:
    return cap.main(
        [
            "run",
            "--checkout",
            str(checkout),
            "--condition",
            condition,
            "--tasks",
            str(tasks_file),
            "--reps",
            str(REPS),
            "--out",
            str(out),
            *args,
        ]
    )


def test_run_writes_jsonl_that_loads_and_scores(tmp_path, checkout, monkeypatch, capsys):
    tasks_file = _write_tasks(tmp_path, TASKS)
    by_prompt = {t["prompt"]: t for t in TASKS["tasks"]}

    def fake_run_one(
        path: Path, prompt: str, model: str, extra_tools: tuple[str, ...] = ()
    ) -> dict[str, Any]:
        task = by_prompt[prompt.rsplit("\n\n", 1)[1]]
        return {
            "result": _fake_answer(task),
            "is_error": False,
            "num_turns": 2,
            "cost_usd": 0.01,
            "output_tokens": 5,
            "wall_s": 1.0,
        }

    monkeypatch.setattr(cap, "run_one", fake_run_one)
    other = _make_checkout(tmp_path, "co-after")
    runs = {}
    for condition, root in (("before", checkout), ("after", other)):
        _head(monkeypatch, f"head-{condition}")
        out = tmp_path / f"{condition}.jsonl"
        assert _run([], tasks_file, root, out, condition) == 0
        runs[condition] = out

    task_ids = {t["id"] for t in TASKS["tasks"]}
    for out in runs.values():
        records = cap.load_records(str(out), task_ids)
        assert len(records) == REPS * len(task_ids)
    capsys.readouterr()
    code = cap.main(
        ["score", "--runs", str(runs["before"]), str(runs["after"]), "--tasks", str(tasks_file)]
    )
    assert code == 0


def test_run_records_error_kind_in_the_progress_line(tmp_path, checkout, monkeypatch, capsys):
    tasks_file = _write_tasks(tmp_path, TASKS)
    _head(monkeypatch, "h")
    monkeypatch.setattr(
        cap,
        "run_one",
        lambda *a: {
            "result": "",
            "is_error": True,
            "error_kind": "timeout",
            "num_turns": None,
            "cost_usd": None,
            "output_tokens": None,
            "wall_s": 1.0,
        },
    )

    code = _run(["--task", "A"], tasks_file, checkout, tmp_path / "o.jsonl", "before")

    line = capsys.readouterr().out.splitlines()[0]
    assert code == 0
    assert "err=timeout" in line
    assert "f1=" not in line


def test_claude_cli_missing_exits_3(tmp_path, monkeypatch):
    monkeypatch.setattr(cap.shutil, "which", lambda name: None)
    out = tmp_path / "o.jsonl"

    code = _run([], _write_tasks(tmp_path, TASKS), tmp_path, out, "before")

    assert code == 3
    assert not out.exists()


def test_checkout_without_skill_exits_2(tmp_path, monkeypatch):
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    out = tmp_path / "o.jsonl"

    code = _run([], _write_tasks(tmp_path, TASKS), tmp_path, out, "before")

    assert code == 2
    assert not out.exists()


def _ok() -> dict[str, Any]:
    return {
        "result": "",
        "is_error": False,
        "num_turns": 1,
        "cost_usd": 0.0,
        "output_tokens": 1,
        "wall_s": 1.0,
    }


def test_named_skill_is_required_and_its_tools_reach_run_one(tmp_path, monkeypatch):
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    _head(monkeypatch, "h")
    root = tmp_path / "co"
    (root / ".claude" / "skills" / "chestertons-fence").mkdir(parents=True)
    (root / ".claude" / "skills" / "chestertons-fence" / "SKILL.md").write_text(
        "x", encoding="utf-8"
    )
    tool = "Bash(git blame:*)"
    data = {**TASKS, "skill": "chestertons-fence", "allowed_tools": [tool]}
    seen: list[tuple[str, ...]] = []

    def fake(path: Path, prompt: str, model: str, extra: tuple[str, ...] = ()) -> dict[str, Any]:
        seen.append(extra)
        return _ok()

    monkeypatch.setattr(cap, "run_one", fake)

    code = _run(["--task", "A"], _write_tasks(tmp_path, data), root, tmp_path / "o.jsonl", "before")

    assert code == 0
    assert seen == [(tool,)] * REPS


def test_checkout_without_the_named_skill_exits_2(tmp_path, checkout, monkeypatch, capsys):
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    data = {**TASKS, "skill": "chestertons-fence"}
    out = tmp_path / "o.jsonl"

    code = _run([], _write_tasks(tmp_path, data), checkout, out, "before")

    assert code == 2
    assert "carries no chestertons-fence" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize(
    "extra",
    [
        {"skill": "Bad_Name"},
        {"skill": "../x"},
        {"allowed_tools": "Read"},
        {"allowed_tools": [""]},
        {"allowed_tools": ["Write"]},
        {"allowed_tools": ["Edit(src/**)"]},
        {"allowed_tools": ["MultiEdit"]},
        {"allowed_tools": [" Write"]},
        {"allowed_tools": ["Bash"]},
        {"allowed_tools": ["Bash(*)"]},
        {"allowed_tools": ["Bash(sh:*)"]},
        {"allowed_tools": ["Bash(bash -c:*)"]},
        {"allowed_tools": ["Bash(/bin/bash:*)"]},
        {"allowed_tools": ["Bash(timeout 5 sh:*)"]},
        {"allowed_tools": ["Bash(python3 -c:*)"]},
        {"allowed_tools": ["Bash(python3:*)"]},
        {"allowed_tools": ["Bash(find:*)"]},
        {"allowed_tools": ["Write (x)"]},
        {"allowed_tools": ["Bash(git:*)"]},
        {"allowed_tools": ["Bash(git reset:*)"]},
        {"allowed_tools": ["Bash(git checkout:*)"]},
        {"allowed_tools": ["Bash(git -C . reset:*)"]},
        {"allowed_tools": ["Bash(rm:*)"]},
        {"allowed_tools": ["Bash(rm -rf .:*)"]},
        {"allowed_tools": ["Bash(cp:*)"]},
        {"allowed_tools": ["Bash(python3 *.py:*)"]},
        {"allowed_tools": ["Bash(python3 src/claude/skills/skillforge/scripts/init_skill.py:*)"]},
        {"allowed_tools": ["Bash(python3 scripts/x.py:*)"]},
    ],
)
def test_bad_skill_or_tool_grant_exits_2_before_any_run(tmp_path, checkout, monkeypatch, extra):
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))

    code = _run([], _write_tasks(tmp_path, {**TASKS, **extra}), checkout, tmp_path / "o", "before")

    assert code == 2


def test_read_only_git_and_script_grants_load(tmp_path):
    script = ".claude/skills/chestertons-fence/scripts/investigate.py"
    tools = ["Bash(git blame:*)", f"Bash(python3 {script}:*)", f"Bash(./{script}:*)"]

    data = cap.load_tasks(_write_tasks(tmp_path, {**TASKS, "allowed_tools": tools}))

    assert data["allowed_tools"] == tools


def test_run_one_grants_extra_tools_and_still_denies_writes(monkeypatch, tmp_path):
    seen: dict[str, list[str]] = {}

    def popen(command, **kwargs):
        seen["argv"] = command
        raise OSError("stop")

    monkeypatch.setattr(cap.subprocess, "Popen", popen)
    with pytest.raises(OSError):
        cap.run_one(tmp_path, "p", "m", ("Bash(git blame:*)",))
    argv = seen["argv"]
    deny = argv.index("--disallowedTools")
    assert argv.index("Bash(git blame:*)") < deny
    assert {"Edit", "Write", "NotebookEdit"} <= set(argv[deny:])


def test_head_failure_exits_3_before_opening_out(tmp_path, checkout, monkeypatch, capsys):
    _head(monkeypatch, None)
    out = tmp_path / "o.jsonl"

    code = _run([], _write_tasks(tmp_path, TASKS), checkout, out, "before")

    assert code == 3
    assert not out.exists()
    assert "git rev-parse HEAD failed: fatal" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("outcome", "text"),
    [
        (subprocess.CompletedProcess([], 128, "", "fatal: not a repo"), "fatal: not a repo"),
        (subprocess.CompletedProcess([], 0, "  \n", ""), "empty output"),
        (FileNotFoundError("git"), "git could not run: git"),
        (subprocess.TimeoutExpired("git", 30), "timed out after 30 s"),
    ],
)
def test_checkout_head_raises_with_the_cause_on_every_failure(tmp_path, monkeypatch, outcome, text):
    def fake(*args, **kwargs):
        assert kwargs["timeout"] == cap.GIT_TIMEOUT_S
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(cap.subprocess, "run", fake)

    with pytest.raises(cap.HeadError, match=text):
        cap._checkout_head(tmp_path)


def test_checkout_head_returns_the_sha(tmp_path, monkeypatch):
    done = subprocess.CompletedProcess([], 0, "abc123\n", "")
    monkeypatch.setattr(cap.subprocess, "run", lambda *a, **k: done)

    assert cap._checkout_head(tmp_path) == "abc123"


BASE = "a" * 40
HEAD = "b" * 40


def _ancestor(monkeypatch, code: int, stderr: str = ""):
    done = subprocess.CompletedProcess([], code, "", stderr)
    monkeypatch.setattr(cap.subprocess, "run", lambda *a, **k: done)


def test_base_commit_warning_is_silent_on_the_base_commit(tmp_path):
    assert cap._base_commit_warning(tmp_path, BASE, BASE) is None


def test_base_commit_warning_names_a_checkout_ahead_of_the_base(tmp_path, monkeypatch):
    _ancestor(monkeypatch, 0)

    warning = cap._base_commit_warning(tmp_path, HEAD, BASE)

    assert warning is not None
    assert "is ahead of base_commit" in warning
    assert HEAD[:9] in warning and BASE[:9] in warning


def test_base_commit_warning_names_an_unrelated_checkout(tmp_path, monkeypatch):
    _ancestor(monkeypatch, 1)

    assert "does not descend from" in cap._base_commit_warning(tmp_path, HEAD, BASE)


def test_base_commit_warning_reports_a_git_failure_with_its_text(tmp_path, monkeypatch):
    _ancestor(monkeypatch, 128, "fatal: Not a valid commit name")

    warning = cap._base_commit_warning(tmp_path, HEAD, BASE)

    assert "could not compare" in warning and "Not a valid commit name" in warning


def test_base_commit_warning_reports_a_git_that_cannot_run(tmp_path, monkeypatch):
    def broken(*a, **k):
        raise subprocess.TimeoutExpired("git", 30)

    monkeypatch.setattr(cap.subprocess, "run", broken)

    assert "could not compare" in cap._base_commit_warning(tmp_path, HEAD, BASE)


def test_base_commit_warning_flags_a_tasks_file_without_one(tmp_path):
    assert "no 'base_commit'" in cap._base_commit_warning(tmp_path, HEAD, None)


def test_run_warns_on_stderr_when_the_checkout_moved_past_base_commit(
    tmp_path, checkout, monkeypatch, capsys
):
    _head(monkeypatch, HEAD)
    _ancestor(monkeypatch, 0)
    monkeypatch.setattr(cap, "run_one", lambda *a: _ok_record())
    data = {**TASKS, "base_commit": BASE}

    code = _run(["--task", "A"], _write_tasks(tmp_path, data), checkout, tmp_path / "o", "after")

    assert code == 0
    assert "is ahead of base_commit" in capsys.readouterr().err


def test_run_is_silent_about_base_commit_when_head_matches(tmp_path, checkout, monkeypatch, capsys):
    _head(monkeypatch, BASE)
    monkeypatch.setattr(cap, "run_one", lambda *a: _ok_record())
    data = {**TASKS, "base_commit": BASE}

    _run(["--task", "A"], _write_tasks(tmp_path, data), checkout, tmp_path / "o", "before")

    assert "base_commit" not in capsys.readouterr().err


def _ok_record() -> dict[str, Any]:
    return {
        "result": "",
        "is_error": False,
        "num_turns": 1,
        "cost_usd": 0.0,
        "output_tokens": 1,
        "wall_s": 0.1,
    }


@pytest.mark.parametrize("base", ["short", "A" * 40, 7, "g" * 40])
def test_malformed_base_commit_exits_2(tmp_path, checkout, monkeypatch, base):
    _head(monkeypatch, "h")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))

    code = _run([], _write_tasks(tmp_path, {**TASKS, "base_commit": base}), checkout,
                tmp_path / "o", "before")  # fmt: skip

    assert code == 2


def test_unknown_grader_kind_exits_2_before_any_run(tmp_path, checkout, monkeypatch, capsys):
    _head(monkeypatch, "h")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    data = json.loads(json.dumps(TASKS))
    data["tasks"][1]["grader"] = "set_f2"

    code = _run([], _write_tasks(tmp_path, data), checkout, tmp_path / "o", "before")

    assert code == 2
    assert "unknown grader 'set_f2'" in capsys.readouterr().err


def test_run_one_child_gets_no_stdin(monkeypatch, tmp_path):
    seen: dict[str, Any] = {}

    class Child:
        returncode = 0

        @property
        def pid(self):
            raise AssertionError("this child has no process: nothing may signal it")

        def communicate(self, timeout=None):
            return json.dumps({"result": "x"}), ""

    def popen(command, **kwargs):
        seen.update(kwargs)
        return Child()

    monkeypatch.setattr(cap.subprocess, "Popen", popen)

    cap.run_one(tmp_path, "p", "m")

    assert seen["stdin"] is subprocess.DEVNULL


def test_set_f1_prefix_lowercases_gold_and_predictions():
    task = {"grader": "set_f1_prefix", "answer_key": "r", "gold": ["ABCDEF123"]}

    score = cap.grade(task, {"r": ["abcdef123"]})
    upper = cap.grade(task, {"r": ["ABCDEF123"]})

    assert score["f1"] == 1.0
    assert upper["f1"] == 1.0


def _tasks_without(key: str) -> dict[str, Any]:
    data = json.loads(json.dumps(TASKS))
    data.pop(key, None)
    return data


def _tasks_with_empty_gold() -> dict[str, Any]:
    data = json.loads(json.dumps(TASKS))
    data["tasks"][0]["gold"] = []
    return data


@pytest.mark.parametrize(
    "data",
    [
        _tasks_without("preamble"),
        {**TASKS, "preamble": "   "},
        {**TASKS, "preamble": 7},
        _tasks_with_empty_gold(),
        [1, 2],
        {**TASKS, "tasks": ["not an object"]},
    ],
)
def test_bad_tasks_file_exits_2_before_any_run(tmp_path, checkout, monkeypatch, data):
    _head(monkeypatch, "h")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    out = tmp_path / "o.jsonl"

    code = _run([], _write_tasks(tmp_path, data), checkout, out, "before")

    assert code == 2
    assert not out.exists()


def test_non_object_tasks_file_is_a_config_error_for_score_too(tmp_path, capsys):
    runs = tmp_path / "r.jsonl"
    runs.write_text("", encoding="utf-8")

    code = cap.main(["score", "--runs", str(runs), "--tasks", str(_write_tasks(tmp_path, [1]))])

    assert code == 2


# --- run_one error observability ---------------------------------------------


class FakeChild:
    """Stand-in for Popen: communicate() returns the outcome or raises it once."""

    def __init__(self, outcome):
        self._outcome = outcome
        self._returncode = getattr(outcome, "returncode", None)
        self._calls = 0
        self._killed = False

    @property
    def pid(self) -> int:
        return 4242

    @property
    def returncode(self):
        return self._returncode

    def was_killed(self) -> bool:
        return self._killed

    def communicate(self, timeout=None):
        self._calls += 1
        if isinstance(self._outcome, BaseException) and self._calls == 1:
            raise self._outcome
        if isinstance(self._outcome, BaseException):
            return "", ""
        return self._outcome.stdout, self._outcome.stderr

    def kill(self):
        self._killed = True


def _patch_run(monkeypatch, outcome):
    child = FakeChild(outcome)
    seen: dict[str, Any] = {}

    def fake_popen(*args, **kwargs):
        seen.update(kwargs)
        return child

    monkeypatch.setattr(cap.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cap.os, "killpg", lambda pid, sig: seen.setdefault("killpg", (pid, sig)))
    return child, seen


def test_run_one_timeout_records_kind_and_stderr_tail(monkeypatch, tmp_path):
    exc = subprocess.TimeoutExpired("claude", 1, stderr=b"x" * 3000)
    child, seen = _patch_run(monkeypatch, exc)

    record = cap.run_one(tmp_path, "p", "m")

    assert seen["start_new_session"] is True
    assert seen["killpg"][0] == child.pid
    assert child.was_killed() is True
    assert record["error_kind"] == "timeout"
    assert record["returncode"] is None
    assert record["stderr"] == "x" * cap.STDERR_TAIL_CHARS


def test_run_one_bad_json_records_kind_returncode_and_stderr(monkeypatch, tmp_path):
    _patch_run(monkeypatch, subprocess.CompletedProcess([], 1, "not json", "boom"))

    record = cap.run_one(tmp_path, "p", "m")

    assert (record["error_kind"], record["returncode"], record["stderr"]) == ("bad_json", 1, "boom")
    assert record["is_error"] is True


def test_run_one_cli_error_records_kind_and_stderr_tail(monkeypatch, tmp_path):
    payload = json.dumps({"is_error": True, "result": "auth failed"})
    _patch_run(monkeypatch, subprocess.CompletedProcess([], 1, payload, "y" * 3000))

    record = cap.run_one(tmp_path, "p", "m")

    assert record["error_kind"] == "cli_error"
    assert record["returncode"] == 1
    assert record["stderr"] == "y" * cap.STDERR_TAIL_CHARS


def test_run_one_success_has_no_error_fields(monkeypatch, tmp_path):
    payload = json.dumps({"result": "ok", "num_turns": 1})
    _patch_run(monkeypatch, subprocess.CompletedProcess([], 0, payload, ""))

    record = cap.run_one(tmp_path, "p", "m")

    assert record["is_error"] is False
    assert "error_kind" not in record


def test_run_one_timeout_survives_killpg_oserror(monkeypatch, tmp_path):
    child, _ = _patch_run(monkeypatch, subprocess.TimeoutExpired("claude", 1))

    def gone(pid, sig):
        raise ProcessLookupError

    monkeypatch.setattr(cap.os, "killpg", gone)

    record = cap.run_one(tmp_path, "p", "m")

    assert record["error_kind"] == "timeout"
    assert child.was_killed() is True


def test_run_one_timeout_without_killpg_still_kills_the_child(monkeypatch, tmp_path):
    child, _ = _patch_run(monkeypatch, subprocess.TimeoutExpired("claude", 1))
    monkeypatch.delattr(cap.os, "killpg")

    record = cap.run_one(tmp_path, "p", "m")

    assert record["error_kind"] == "timeout"
    assert child.was_killed() is True


def test_run_one_timeout_does_not_hang_on_a_stuck_reap(monkeypatch, tmp_path):
    child, _ = _patch_run(monkeypatch, subprocess.TimeoutExpired("claude", 1))
    reaps: list[object] = []

    def stuck(timeout=None):
        reaps.append(timeout)
        raise subprocess.TimeoutExpired("claude", timeout or 0)

    monkeypatch.setattr(child, "communicate", stuck)

    record = cap.run_one(tmp_path, "p", "m")

    assert record["error_kind"] == "timeout"
    assert reaps[-1] == cap.GIT_TIMEOUT_S


# --- extraction, deny rules, empty tasks, score paths -------------------------


def test_extract_answer_unterminated_draft_does_not_hide_final_block():
    text = '```json\n{"top": ["draft"\n```json\n{"top": ["final"]}\n```'

    assert cap.extract_answer(text) == {"top": ["final"]}


def test_extract_answer_returns_none_without_a_usable_block():
    assert cap.extract_answer("no fences") is None
    assert cap.extract_answer("```json\n[1]\n```") is None
    assert cap.extract_answer("```json\n{not json\n```") is None


def test_eval_in_repo_flag_is_denied(monkeypatch, tmp_path):
    seen: list[list[str]] = []
    child = FakeChild(subprocess.CompletedProcess([], 0, "{}", ""))

    def fake_popen(command, **kwargs):
        seen.append(command)
        return child

    def no_group_kill(pid, sig):
        raise AssertionError(f"os.killpg({pid!r}, {sig!r}): the fake pid must not reach the kernel")

    monkeypatch.setattr(cap.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(cap.os, "killpg", no_group_kill, raising=False)  # absent on Windows

    cap.run_one(tmp_path, "p", "m")

    denied = seen[0][seen[0].index("--disallowedTools") + 1 :]
    assert cap.DENY_EVAL_IN_REPO in denied
    assert "*--allow-in-repo*" in cap.DENY_EVAL_IN_REPO
    assert "bootstrap_eval.py" in cap.DENY_EVAL_IN_REPO


def test_git_output_and_mine_out_flags_are_denied(monkeypatch, tmp_path):
    child, seen = _patch_run(monkeypatch, subprocess.CompletedProcess([], 0, "{}", ""))
    commands: list[list[str]] = []
    monkeypatch.setattr(cap.subprocess, "Popen", lambda cmd, **kw: commands.append(cmd) or child)

    cap.run_one(tmp_path, "p", "m")

    denied = commands[0][commands[0].index("--disallowedTools") + 1 :]
    assert "Bash(git *--output*)" in denied
    for script in ("bootstrap_mine.py", "bootstrap_eval.py", "bootstrap_boundary.py"):
        assert any(f"{script} *--out*" in rule for rule in denied)


def test_duplicate_task_id_exits_2(tmp_path, checkout, monkeypatch):
    _head(monkeypatch, "h")
    data = {**TASKS, "tasks": [TASKS["tasks"][0], TASKS["tasks"][0]]}

    code = _run([], _write_tasks(tmp_path, data), checkout, tmp_path / "o.jsonl", "before")

    assert code == 2


def test_empty_tasks_list_exits_2(tmp_path, checkout, monkeypatch):
    _head(monkeypatch, "h")
    data = {**TASKS, "tasks": []}

    code = _run([], _write_tasks(tmp_path, data), checkout, tmp_path / "o.jsonl", "before")

    assert code == 2


def _record(task: str, condition: str, head: str, *, error: bool = False) -> dict[str, Any]:
    return {
        "task": task,
        "condition": condition,
        "model": "m",
        "checkout_head": head,
        "answer": {"top": ["c"]},
        "is_error": error,
        "num_turns": 1,
        "cost_usd": 0.1,
        "wall_s": 1.0,
    }


def _runs_file(tmp_path: Path, records: list[dict[str, Any]]) -> Path:
    path = tmp_path / "r.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return path


def test_score_unknown_task_id_exits_2(tmp_path, capsys):
    tasks = _write_tasks(tmp_path, TASKS)
    runs = _runs_file(tmp_path, [_record("ZZ", "before", "h1")])

    code = cap.main(["score", "--runs", str(runs), "--tasks", str(tasks)])

    assert code == 2
    assert "unknown task" in capsys.readouterr().err


def test_score_writes_out_file_and_warns_on_errors(tmp_path, capsys):
    tasks = _write_tasks(tmp_path, TASKS)
    records = [
        _record(t, c, f"{c}-{t}", error=(t == "A" and c == "before" and i == 0))
        for t in ("A", "B")
        for c in ("before", "after")
        for i in range(2)
    ]
    runs = _runs_file(tmp_path, records)
    out = tmp_path / "report.json"

    code = cap.main(["score", "--runs", str(runs), "--tasks", str(tasks), "--out", str(out)])

    captured = capsys.readouterr()
    assert code == 1
    assert json.loads(out.read_text(encoding="utf-8"))["A"]["before"]["errors"] == 1
    assert "warning" in captured.err and "A/before" in captured.err


def test_load_records_skips_blank_lines_and_rejects_non_json(tmp_path):
    path = tmp_path / "r.jsonl"
    path.write_text("\n" + json.dumps(_record("A", "before", "h")) + "\n\n", encoding="utf-8")

    assert len(cap.load_records(str(path), {"A"})) == 1


def test_extract_answer_skips_a_deeply_nested_block_instead_of_crashing():
    text = '```json\n{"top": ["a"]}\n```\n```json\n' + "[" * 200_000 + "\n```"

    assert cap.extract_answer(text) == {"top": ["a"]}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _gold_layout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    tasks = repo / "evals" / "x" / "tasks.json"
    tasks.parent.mkdir(parents=True)
    tasks.write_text(json.dumps(TASKS), encoding="utf-8")
    monkeypatch.setattr(cap, "_REPO_ROOT", repo)
    return tasks, _make_checkout(tmp_path, "gold-co")


def test_checkout_holding_the_tasks_file_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    tasks, co = _gold_layout(tmp_path, monkeypatch)
    (co / "evals" / "x").mkdir(parents=True)
    (co / "evals" / "x" / "tasks.json").write_text("{}", encoding="utf-8")
    out = tmp_path / "o.jsonl"

    code = _run([], tasks, co, out, "before")

    assert code == 2
    assert "can read the gold" in capsys.readouterr().err
    assert not out.exists()


def test_checkout_whose_refs_added_the_tasks_file_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    tasks, co = _gold_layout(tmp_path, monkeypatch)
    _git(co, "init", "-q")
    _git(co, "add", "-A")
    _git(co, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "skill")
    (co / "evals" / "x").mkdir(parents=True)
    (co / "evals" / "x" / "tasks.json").write_text("{}", encoding="utf-8")
    _git(co, "add", "-A")
    _git(co, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "add gold")
    _git(co, "branch", "-q", "gold")
    _git(co, "reset", "-q", "--hard", "HEAD~1")
    out = tmp_path / "o.jsonl"

    code = _run([], tasks, co, out, "before")

    assert code == 2
    assert "refs reach evals/x/tasks.json" in capsys.readouterr().err
    assert not out.exists()


def test_tasks_file_inside_a_checkout_outside_the_repo_exits_2(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cap.shutil, "which", lambda name: "/bin/claude")
    monkeypatch.setattr(cap, "run_one", lambda *a: pytest.fail("run_one must not be called"))
    monkeypatch.setattr(cap, "_REPO_ROOT", tmp_path / "runner")
    co = _make_checkout(tmp_path, "bench")
    tasks = co / "evals" / "cases.json"
    tasks.parent.mkdir(parents=True)
    tasks.write_text(json.dumps(TASKS), encoding="utf-8")
    out = tmp_path / "o.jsonl"

    code = _run([], tasks, co, out, "before")

    assert code == 2
    assert "can read the gold" in capsys.readouterr().err
    assert not out.exists()


def test_clean_checkout_and_outside_tasks_file_pass_the_gold_check(tmp_path, monkeypatch):
    tasks, co = _gold_layout(tmp_path, monkeypatch)
    _git(co, "init", "-q")
    _git(co, "add", "-A")
    _git(co, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "skill only")

    assert cap._gold_exposure(co, tasks) is None
    assert cap._gold_exposure(co, _write_tasks(tmp_path, TASKS)) is None


def test_failed_history_check_blocks_the_run(tmp_path, monkeypatch):
    tasks, co = _gold_layout(tmp_path, monkeypatch)

    reason = cap._gold_exposure(co, tasks)

    assert reason is not None
    assert reason.startswith(f"could not check {co} history for evals/x/tasks.json")
