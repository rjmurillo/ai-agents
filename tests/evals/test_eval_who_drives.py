# taste-lint: ignore file-size, one offline suite covers schema, guards, orchestration, and scoring.
"""Offline tests for scripts/eval/eval_who_drives.py. No test calls a model."""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "eval" / "eval_who_drives.py"
_SPEC = importlib.util.spec_from_file_location("eval_who_drives", SCRIPT)
if _SPEC is None or _SPEC.loader is None:
    pytest.fail(f"cannot load {SCRIPT}")
wd = importlib.util.module_from_spec(_SPEC)
# The runner puts scripts/eval on sys.path to import its siblings. Restore the
# path after the load, so that directory cannot shadow imports in later tests.
_SAVED_PATH = list(sys.path)
_SPEC.loader.exec_module(wd)
sys.path[:] = _SAVED_PATH

JsonObject = dict[str, Any]
# A field value in a task or a run record.
Field = str | int | float | bool | list[str] | list[int] | dict[str, int] | None
Mutation = Callable[[JsonObject], Any]
T = TypeVar("T")

REAL: JsonObject = json.loads(wd.DEFAULT_TASKS.read_text(encoding="utf-8"))
BASE = REAL["base_commit"]
TASK_IDS = [t["id"] for t in REAL["tasks"]]
OBSERVED = ["claude-haiku-observed"]
FAKE_CLI = "/bin/claude"
TERMS = tuple(wd.WRONG_TURN_TERMS)


def _expect(what: str, *, ok: bool) -> None:
    if not ok:
        pytest.fail(what)


def _expect_equal(actual: T, expected: T, what: str) -> None:
    if actual != expected:
        pytest.fail(f"{what}: expected {expected!r}, got {actual!r}")


def _expect_in(needle: str, haystack: str, what: str) -> None:
    if needle not in haystack:
        pytest.fail(f"{what}: {needle!r} not in {haystack[-400:]!r}")


def _task(task_id: str) -> JsonObject:
    return next(t for t in REAL["tasks"] if t["id"] == task_id)


def _step(data: JsonObject, task_index: int, step_index: int) -> JsonObject:
    steps: list[JsonObject] = data["tasks"][task_index]["pipeline_steps"]
    return steps[step_index]


def _subscribed(_executable: str) -> bool:
    return True


@pytest.fixture(autouse=True)
def _no_metered_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wd, "subscription_login", _subscribed)
    monkeypatch.delenv(wd.SUBSCRIPTION_ENV, raising=False)
    for name in wd.METERED_ENV:
        monkeypatch.delenv(name, raising=False)
    for name in [n for n in wd.os.environ if n.startswith(wd.CLOUD_SWITCH_PREFIX)]:
        monkeypatch.delenv(name)


def _write(folder: Path, data: JsonObject, name: str = "tasks.json") -> Path:
    path = folder / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _checkout(tmp_path: Path) -> Path:
    root = tmp_path / "clone"
    for rel in wd.HELPER_SCRIPTS.values():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("print('{}')\n", encoding="utf-8")
    return root


def _which(_name: str) -> str:
    return FAKE_CLI


def _no_exposure(_checkout: Path, _tasks: Path) -> str:
    return ""


def _base_head(_checkout: Path) -> str:
    return BASE


def _clean(_checkout: Path) -> str:
    return ""


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Make a fake standalone clone at base_commit, with a CLI on PATH and no gold exposure.

    Returns:
        The clone root.
    """
    monkeypatch.setattr(wd.shutil, "which", _which)
    monkeypatch.setattr(wd, "gold_exposure", _no_exposure)
    monkeypatch.setattr(wd, "checkout_head", _base_head)
    monkeypatch.setattr(wd, "checkout_changes", _clean)
    return _checkout(tmp_path)


def _gold_answer(task: JsonObject) -> str:
    return "done\n```json\n" + json.dumps({task["answer_key"]: task["gold"]}) + "\n```\n"


def _cli_result(result: str, cost: float | None = 0.01) -> JsonObject:
    return {
        "result": result,
        "observed_models": OBSERVED,
        "is_error": False,
        "num_turns": 3,
        "cost_usd": cost,
        "output_tokens": 10,
        "wall_s": 1.0,
        "trace": {"failed_or_denied_calls": 0, "repeated_calls": 0, "cost_usd": cost},
        "stream": '{"type": "result"}\n',
    }


def _task_for(command: list[str]) -> JsonObject:
    return next(t for t in REAL["tasks"] if t["prompt"] in command[2])


def _run_args(clone: Path, tmp_path: Path, *extra: str) -> list[str]:
    runs = str(tmp_path / "runs")
    return ["run", "--checkout", str(clone), "--run-id", "r1", "--runs-root", runs, *extra]


def _refuse_model_call(_command: list[str], _checkout: Path) -> JsonObject:
    pytest.fail("no model call is allowed here")


# ---------------------------------------------------------------- schema


def test_real_tasks_file_is_valid_and_its_gold_grades_perfect() -> None:
    data = wd.load_tasks(wd.DEFAULT_TASKS)
    _expect("4 to 6 tasks", ok=wd.MIN_TASKS <= len(data["tasks"]) <= wd.MAX_TASKS)
    _expect("40-hex base_commit", ok=bool(wd.cap.BASE_COMMIT_RE.fullmatch(data["base_commit"])))
    branches = [t["id"] for t in data["tasks"] if t["unexpected_branch"] is not None]
    _expect_equal(branches, ["T3-revert-targets", "T5-todo-comments"], "branch tasks")
    for task in data["tasks"]:
        score = wd.cap.grade(task, {task["answer_key"]: task["gold"]})
        _expect_equal(score["f1"], 1.0, f"{task['id']} gold F1")


def _drop(key: str) -> Mutation:
    return lambda d: d.pop(key)


def _set(key: str, value: Field) -> Mutation:
    return lambda d: d.update({key: value})


def _task_edit(index: int, edit: Mutation) -> Mutation:
    return lambda d: edit(d["tasks"][index])


def _step_edit(edit: Mutation) -> Mutation:
    return lambda d: edit(_step(d, 1, 0))


BAD_SCHEMAS = [
    (_drop("base_commit"), "base_commit"),
    (_set("base_commit", "abc123"), "base_commit"),
    (_drop("map_guidance"), "map_guidance"),
    (lambda d: d.update({"tasks": d["tasks"][:3]}), "expected 4 to 6 tasks"),
    (_task_edit(0, _drop("gold_derivation")), "gold_derivation"),
    (_task_edit(0, _drop("unexpected_branch")), "unexpected_branch"),
    (_task_edit(0, _set("gps_steps", [])), "gps_steps"),
    (_step_edit(_set("helper", "rm")), "unknown helper"),
    (_step_edit(_set("helper", [])), "unknown helper"),
    (_step_edit(lambda s: s["args"].extend(["--prs-json", "x.json"])), "forbidden flag"),
    (_step_edit(lambda s: s["args"].extend(["--repo", "/srv/other"])), "exactly one '--repo .'"),
    (_step_edit(lambda s: s["args"].__setitem__(2, "..")), "exactly one '--repo .'"),
    (_step_edit(lambda s: s["args"].append("/etc/hosts")), "reads outside the checkout"),
    (_step_edit(lambda s: s["args"].append("../other/*/SKILL.md")), "reads outside the checkout"),
    (_step_edit(lambda s: s["args"].append("--exclude=~/x")), "reads outside the checkout"),
    (_step_edit(lambda s: s["args"].append("../private=notes.md")), "reads outside the checkout"),
    (_step_edit(lambda s: s["args"].extend(["--out", "x.json"])), "forbidden flag"),
    (_step_edit(lambda s: s["args"].append("--out=x.json")), "forbidden flag"),
    (_task_edit(1, lambda t: t["pipeline_steps"].reverse()), "only the last pipeline step"),
    (_task_edit(1, lambda t: t["pipeline_steps"].pop(0)), "helper steps and a model step"),
    (_step_edit(_set("ok_exits", [])), "ok_exits"),
    (_task_edit(2, _set("unexpected_branch", None)), "need at least 2"),
]


@pytest.mark.parametrize(("mutate", "message"), BAD_SCHEMAS)
def test_load_tasks_refuses_bad_schema(tmp_path: Path, mutate: Mutation, message: str) -> None:
    data = copy.deepcopy(REAL)
    mutate(data)
    with pytest.raises(ValueError, match=message):
        wd.load_tasks(_write(tmp_path, data))


@pytest.mark.parametrize("path", ["docs/report=~draft.md", "notes=a.md", "src/x..y.py"])
def test_load_tasks_keeps_a_positional_path_inside_the_checkout(tmp_path: Path, path: str) -> None:
    data = copy.deepcopy(REAL)
    _step(data, 1, 0)["args"].append(path)
    loaded = wd.load_tasks(_write(tmp_path, data))
    _expect(f"{path} kept", ok=_step(loaded, 1, 0)["args"][-1] == path)


# ---------------------------------------------------------------- commands and prompts


def test_pipeline_helpers_are_the_exact_scripts_agent_hybrid_may_call() -> None:
    grants = wd.helper_grants()
    for task in REAL["tasks"]:
        for step in task["pipeline_steps"][:-1]:
            argv = wd.helper_argv(step, wd.REPO_ROOT)
            expected = [wd.HELPER_INTERPRETER, wd.HELPER_SCRIPTS[step["helper"]]]
            _expect_equal(argv[:2], expected, f"{task['id']} helper argv")
            _expect(f"{argv[1]} is granted", ok=f"Bash({argv[0]} {argv[1]}:*)" in grants)


def _allowed(command: list[str]) -> set[str]:
    return set(command[command.index("--allowedTools") + 1 : command.index("--disallowedTools")])


def test_only_agent_hybrid_gets_helper_grants() -> None:
    for condition in ("no_skill", "map", "gps", "agent_hybrid"):
        allowed = _allowed(wd.agent_command("p", "m", condition))
        _expect(f"{condition} keeps read-only tools", ok=set(wd.READ_ONLY_TOOLS) <= allowed)
        has_helpers = set(wd.helper_grants()) <= allowed
        _expect_equal(has_helpers, condition == "agent_hybrid", f"{condition} helper grants")
        write_tools = {"Edit", "Write", "MultiEdit", "NotebookEdit", "Bash"} & allowed
        _expect_equal(write_tools, set(), f"{condition} write grants")


def test_disallowed_tools_cover_writes_and_helper_write_flags() -> None:
    denied = set(wd.DISALLOWED_TOOLS)
    _expect("write tools denied", ok={"Edit", "MultiEdit", "Write", "NotebookEdit"} <= denied)
    for path in wd.HELPER_SCRIPTS.values():
        for flag in ("--out", "--allow-commands", "--allow-in-repo"):
            rule = f"Bash({wd.HELPER_INTERPRETER} {path} *{flag}*)"
            _expect(f"{rule} denied", ok=rule in denied)


def test_disallowed_tools_keep_the_helper_in_the_checkout() -> None:
    denied = set(wd.DISALLOWED_TOOLS)
    for path in wd.HELPER_SCRIPTS.values():
        for pattern in ("*--repo /*", "*--repo ..*", "*--repo *--repo*", "*--repo=*"):
            rule = f"Bash({wd.HELPER_INTERPRETER} {path} {pattern})"
            _expect(f"{rule} denied", ok=rule in denied)
        for flag in ("--prs-json", "--hosted-json", "--authored"):
            rule = f"Bash({wd.HELPER_INTERPRETER} {path} *{flag}*)"
            _expect(f"{rule} denied", ok=rule in denied)


def test_substep_command_grants_no_tools() -> None:
    command = wd.substep_command("p", "m")
    _expect_equal(command[command.index("--tools") + 1], "", "--tools value")
    _expect("no allowlist", ok="--allowedTools" not in command)


def _flag_value(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]


@pytest.mark.parametrize(
    "command",
    [wd.substep_command("p", "m"), *(wd.agent_command("p", "m", c) for c in wd.CONDITIONS[:4])],
)
def test_every_command_drops_settings_files_and_mcp_servers(command: list[str]) -> None:
    _expect_equal(_flag_value(command, "--setting-sources"), "", "--setting-sources value")
    _expect("strict MCP config", ok="--strict-mcp-config" in command)
    mcp = json.loads(_flag_value(command, "--mcp-config"))
    _expect_equal(mcp, {"mcpServers": {}}, "MCP config")


def test_agent_commands_limit_the_built_in_tools() -> None:
    for condition in wd.CONDITIONS[:4]:
        command = wd.agent_command("p", "m", condition)
        _expect_equal(_flag_value(command, "--tools"), "Read,Grep,Glob,Bash", condition)


def test_condition_prompts_differ_only_in_their_guidance() -> None:
    task = REAL["tasks"][0]
    for condition in wd.CONDITIONS[:4]:
        prompt = wd.agent_prompt(REAL, task, condition)
        _expect(f"{condition} preamble first", ok=prompt.startswith(REAL["preamble"]))
        _expect(f"{condition} task last", ok=prompt.endswith(task["prompt"]))
        has_map = REAL["map_guidance"] in prompt
        _expect_equal(has_map, condition in wd.MAP_CONDITIONS, f"{condition} map")
        _expect_equal(wd.GPS_HEADER in prompt, condition == "gps", f"{condition} gps")
        has_tools = wd.instruments_text() in prompt
        _expect_equal(has_tools, condition == "agent_hybrid", f"{condition} instruments")
    _expect_in(task["gps_steps"][0], wd.agent_prompt(REAL, task, "gps"), "gps recipe")


# ---------------------------------------------------------------- run guards


@pytest.mark.parametrize(
    "name", ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_X"]
)
def test_run_refuses_a_metered_credential(
    clone: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    monkeypatch.setenv(name, "set-by-test")
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 4, "exit")
    err = capsys.readouterr().err
    _expect_in(name, err, "refusal names the variable")
    _expect("value not printed", ok="set-by-test" not in err)


def _not_subscribed(_executable: str) -> bool:
    return False


def test_run_refuses_a_cli_without_a_subscription_login(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(wd, "subscription_login", _not_subscribed)
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 4, "exit")
    _expect_in("claude.ai subscription login", capsys.readouterr().err, "refusal")


def test_login_source_prefers_the_exported_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _expect_equal(wd.login_source(FAKE_CLI), "stored-login", "stored login")
    monkeypatch.setenv(wd.SUBSCRIPTION_ENV, "set-by-test")
    monkeypatch.setattr(wd, "subscription_login", _not_subscribed)
    _expect_equal(wd.login_source(FAKE_CLI), "env-oauth-token", "exported token")
    monkeypatch.delenv(wd.SUBSCRIPTION_ENV)
    _expect("no credential", ok=wd.login_source(FAKE_CLI) is None)


def test_subscription_login_uses_the_repo_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str] = []

    def probe(executable: str, _environ: dict[str, str]) -> bool:
        seen.append(executable)
        return True

    monkeypatch.undo()
    monkeypatch.setattr(wd, "claude_login_probe", probe)
    _expect("probe answer", ok=wd.subscription_login(FAKE_CLI))
    _expect_equal(seen, [FAKE_CLI], "probe calls")


def _dirty(_checkout: Path) -> str:
    return " M .claude/skills/plan/SKILL.md"


def test_run_refuses_a_checkout_with_local_changes(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wd, "checkout_changes", _dirty)
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")


def test_checkout_changes_reads_git_status(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    _git(tmp_path, "add", "a.txt")
    _git(tmp_path, "commit", "-q", "-m", "a")
    _expect_equal(wd.checkout_changes(tmp_path), "", "clean checkout")
    (tmp_path / "a.txt").write_text("b\n", encoding="utf-8")
    (tmp_path / "new.txt").write_text("n\n", encoding="utf-8")
    changes = wd.checkout_changes(tmp_path)
    _expect_in("a.txt", changes, "modified file")
    _expect_in("new.txt", changes, "untracked file")


def test_checkout_changes_reports_a_git_failure(tmp_path: Path) -> None:
    _expect_in("git status failed", wd.checkout_changes(tmp_path / "none"), "failure text")


def test_run_refuses_a_run_id_another_run_holds(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    lock = tmp_path / "runs" / "r1" / "runs.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text("", encoding="utf-8")
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")
    _expect("the other run's lock stays", ok=lock.exists())


def test_run_refuses_to_resume_after_a_cell_with_unknown_cost(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_prior(tmp_path, _record("no_skill", TASK_IDS[0], cost_usd=None))
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")
    _expect_in("no reported cost", capsys.readouterr().err, "refusal")


def test_run_refuses_to_resume_with_changed_task_inputs(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_prior(tmp_path, _record("no_skill", TASK_IDS[0], inputs_sha="0" * 16))
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")


def test_inputs_sha_ignores_gold_but_not_guidance() -> None:
    base = wd.inputs_sha(REAL)
    gold_fix = copy.deepcopy(REAL)
    gold_fix["tasks"][0]["gold"] = []
    gold_fix["tasks"][0]["gold_derivation"] = "other"
    _expect_equal(wd.inputs_sha(gold_fix), base, "gold-only change")
    guidance = copy.deepcopy(REAL)
    guidance["map_guidance"] += " More."
    _expect("guidance change", ok=wd.inputs_sha(guidance) != base)


@pytest.mark.parametrize("ceiling", ["0", "-1", "nan", "inf"])
def test_run_refuses_a_bad_ceiling(clone: Path, tmp_path: Path, ceiling: str) -> None:
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", ceiling)), 2, "exit")


def test_run_refuses_a_checkout_that_holds_the_tasks_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(wd.shutil, "which", _which)
    root = _checkout(tmp_path)
    tasks = _write(root, REAL)
    args = _run_args(root, tmp_path, "--ceiling-usd", "5", "--tasks", str(tasks))
    _expect_equal(wd.main(args), 2, "exit")
    _expect_in("so the agent can read the gold", capsys.readouterr().err, "refusal")


def _git(cwd: Path, *args: str) -> None:
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", *args]
    wd.process.run(command, cwd=cwd, check=True, capture_output=True, encoding="utf-8")


def test_run_refuses_a_checkout_whose_refs_reach_the_tasks_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(wd.shutil, "which", _which)
    root = _checkout(tmp_path)
    rel = wd.DEFAULT_TASKS.relative_to(wd.REPO_ROOT)
    _git(root, "init", "-q")
    (root / rel).parent.mkdir(parents=True)
    (root / rel).write_text("{}", encoding="utf-8")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "add gold")
    _git(root, "rm", "-q", str(rel))
    _git(root, "commit", "-q", "-m", "drop gold")
    _expect_equal(wd.main(_run_args(root, tmp_path, "--ceiling-usd", "5")), 2, "exit")
    _expect_in("git show can reveal the gold", capsys.readouterr().err, "refusal")


def _other_head(_checkout: Path) -> str:
    return "f" * 40


def test_run_refuses_a_head_that_is_not_base_commit(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wd, "checkout_head", _other_head)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")


def test_run_refuses_a_checkout_without_the_helper_scripts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wd.shutil, "which", _which)
    monkeypatch.setattr(wd, "gold_exposure", _no_exposure)
    empty = tmp_path / "empty"
    empty.mkdir()
    _expect_equal(wd.main(_run_args(empty, tmp_path, "--ceiling-usd", "5")), 2, "exit")


def test_run_refuses_an_unknown_task(clone: Path, tmp_path: Path) -> None:
    args = _run_args(clone, tmp_path, "--ceiling-usd", "5", "--task", "T9-none")
    _expect_equal(wd.main(args), 2, "exit")


def _write_prior(tmp_path: Path, *records: JsonObject) -> Path:
    prior = tmp_path / "runs" / "r1" / "runs.jsonl"
    prior.parent.mkdir(parents=True, exist_ok=True)
    prior.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return prior


def test_run_refuses_to_append_to_runs_from_another_model(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_prior(tmp_path, _record("no_skill", TASK_IDS[0], model="other"))
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 2, "exit")


# ---------------------------------------------------------------- ceiling


def test_ceiling_stops_before_the_next_cell_and_keeps_records(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake(command: list[str], _checkout: Path) -> JsonObject:
        calls.append(command)
        return _cli_result(_gold_answer(_task_for(command)), cost=0.4)

    monkeypatch.setattr(wd, "invoke_cli", fake)
    args = _run_args(clone, tmp_path, "--ceiling-usd", "1.0", "--condition", "no_skill")
    _expect_equal(wd.main(args), 1, "exit")
    lines = (tmp_path / "runs" / "r1" / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    # 0.4 spent: 0.4 + 0.4 <= 1.0 runs a second cell; 0.8 + 0.4 > 1.0 stops before a third.
    _expect_equal((len(calls), len(lines)), (2, 2), "calls and records")


def test_ceiling_counts_spend_already_in_the_runs_file(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_prior(tmp_path, _record("no_skill", TASK_IDS[0], cost_usd=2.0))
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "2.0")), 1, "exit")


def test_a_cell_without_a_reported_cost_stops_the_run(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake(command: list[str], _checkout: Path) -> JsonObject:
        calls.append(command)
        return _cli_result(_gold_answer(_task_for(command)), cost=None)

    monkeypatch.setattr(wd, "invoke_cli", fake)
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "5")), 1, "exit")
    _expect_equal(len(calls), 1, "model calls")


def _gold_cli(command: list[str], _checkout: Path) -> JsonObject:
    return _cli_result(_gold_answer(_task_for(command)))


def _fixed_argv(_step: JsonObject, _checkout: Path) -> list[str]:
    return ["python3", "h.py"]


def _empty_helper(_argv: list[str], _checkout: Path) -> JsonObject:
    return {"returncode": 0, "stdout": "{}", "stderr": ""}


def test_full_mocked_run_writes_every_cell_and_resumes_without_repeats(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wd, "invoke_cli", _gold_cli)
    monkeypatch.setattr(wd, "helper_argv", _fixed_argv)
    monkeypatch.setattr(wd, "run_helper", _empty_helper)
    args = _run_args(clone, tmp_path, "--ceiling-usd", "5", "--reps", "1")
    _expect_equal(wd.main(args), 0, "first exit")
    path = tmp_path / "runs" / "r1" / "runs.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    _expect_equal(len(records), len(TASK_IDS) * len(wd.CONDITIONS), "records")
    _expect_equal({r["model"] for r in records}, {wd.DEFAULT_MODEL}, "models")
    scores = {(r["score"]["f1"], r["wrong_turns"]) for r in records}
    _expect_equal(scores, {(1.0, 0)}, "f1 and wrong turns")
    _expect_equal(wd.main(args), 0, "resume exit")
    run_dir = tmp_path / "runs" / "r1"
    _expect("lock removed", ok=not (run_dir / "runs.lock").exists())
    _expect("in-flight marker removed", ok=not (run_dir / wd.IN_FLIGHT_FILE).exists())
    traces = {r["trace_file"] for r in records}
    _expect_equal(len(traces), len(records), "one trace file per cell")
    _expect("no stream in records", ok=all("stream" not in r for r in records))
    first = (run_dir / records[0]["trace_file"]).read_text(encoding="utf-8")
    _expect_in('"type": "result"', first, "trace content")
    _expect_equal(len(path.read_text(encoding="utf-8").splitlines()), len(records), "no repeats")


def _interrupt(_command: list[str], _checkout: Path) -> JsonObject:
    raise KeyboardInterrupt


def test_no_ceiling_runs_every_cell_without_a_reported_cost_and_resumes(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(command: list[str], _checkout: Path) -> JsonObject:
        return _cli_result(_gold_answer(_task_for(command)), cost=None)

    monkeypatch.setattr(wd, "invoke_cli", fake)
    args = _run_args(clone, tmp_path, "--condition", "no_skill", "--reps", "1")
    _expect_equal(wd.main(args), 0, "exit")
    path = tmp_path / "runs" / "r1" / "runs.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    _expect_equal([r["cost_usd"] for r in records], [None] * len(TASK_IDS), "costs")
    _expect_equal(wd.main(args), 0, "resume exit")


def test_no_ceiling_resumes_after_an_interrupted_cell(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(wd, "invoke_cli", _interrupt)
    args = _run_args(clone, tmp_path, "--condition", "no_skill", "--reps", "1")
    with pytest.raises(KeyboardInterrupt):
        wd.main(args)
    monkeypatch.setattr(wd, "invoke_cli", _gold_cli)
    _expect_equal(wd.main(args), 0, "resume exit")
    run_dir = tmp_path / "runs" / "r1"
    _expect("marker consumed", ok=not (run_dir / wd.IN_FLIGHT_FILE).exists())
    _expect_in(f"{wd.CHARGES_FILE} has no cost", capsys.readouterr().err, "note")
    lines = (run_dir / "runs.jsonl").read_text(encoding="utf-8").splitlines()
    _expect_equal(len(lines), len(TASK_IDS), "records")
    # A later run that does pass a ceiling still cannot bound the unknown spend.
    _expect_equal(wd.main([*args, "--ceiling-usd", "5"]), 2, "exit with a ceiling")
    _expect_in(wd.CHARGES_FILE, capsys.readouterr().err, "message")


@pytest.mark.parametrize("good_every", [0, wd.ERROR_STREAK])
def test_no_ceiling_stops_when_cells_keep_failing(
    clone: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    good_every: int,
) -> None:
    seen: list[str] = []

    def fake(command: list[str], checkout: Path) -> JsonObject:
        seen.append(command[2])
        if good_every and not len(seen) % good_every:
            return _gold_cli(command, checkout)
        return _cli_result("", cost=None) | {"is_error": True, "error_kind": "cli_error"}

    monkeypatch.setattr(wd, "invoke_cli", fake)
    args = _run_args(clone, tmp_path, "--condition", "no_skill", "--reps", "2")
    _expect_equal(wd.main(args), 1, "exit")
    every_cell = 2 * len(TASK_IDS)
    _expect_equal(len(seen), every_cell if good_every else wd.ERROR_STREAK, "cells started")
    stopped = "cells in a row errored, the last with cli_error" in capsys.readouterr().err
    _expect_equal(stopped, not good_every, "streak stop")


@pytest.mark.parametrize(
    ("only", "started"),
    [
        ([], [task for task in TASK_IDS for _ in range(3)]),
        # With that task alone, the first cell of the second repetition stops the run.
        (["--task", TASK_IDS[0], "--reps", "3"], [TASK_IDS[0]] * 4),
    ],
)
def test_one_hard_task_does_not_stop_the_other_tasks(
    clone: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    only: list[str],
    started: list[str],
) -> None:
    seen: list[str] = []

    def fake(command: list[str], checkout: Path) -> JsonObject:
        seen.append(_task_for(command)["id"])
        if seen[-1] == TASK_IDS[0]:
            return _cli_result("", cost=None) | {"is_error": True, "error_kind": "timeout"}
        return _gold_cli(command, checkout)

    monkeypatch.setattr(wd, "invoke_cli", fake)
    conditions = [x for name in ("no_skill", "map", "gps") for x in ("--condition", name)]
    args = _run_args(clone, tmp_path, "--reps", "1", *conditions, *only)
    _expect_equal(wd.main(args), 1, "exit")
    _expect_equal(seen, started, "cells started")


def test_an_interrupted_cell_leaves_its_marker_and_blocks_resume(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wd, "invoke_cli", _interrupt)
    args = _run_args(clone, tmp_path, "--ceiling-usd", "5", "--condition", "no_skill")
    with pytest.raises(KeyboardInterrupt):
        wd.main(args)
    run_dir = tmp_path / "runs" / "r1"
    marker = json.loads((run_dir / wd.IN_FLIGHT_FILE).read_text(encoding="utf-8"))
    _expect_equal((marker["condition"], marker["rep"]), ("no_skill", 0), "marker cell")
    _expect_equal(len(marker["attempt"]), 32, "attempt id")
    _expect("lock released", ok=not (run_dir / "runs.lock").exists())
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    _expect_equal(wd.main(args), 2, "resume exit")


def test_a_reconciled_marker_becomes_a_charge_the_budget_counts(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_dir = tmp_path / "runs" / "r1"
    run_dir.mkdir(parents=True)
    marker = {"condition": "no_skill", "task": TASK_IDS[0], "rep": 0, "cost_usd": 2.0}
    (run_dir / wd.IN_FLIGHT_FILE).write_text(json.dumps(marker), encoding="utf-8")
    monkeypatch.setattr(wd, "invoke_cli", _refuse_model_call)
    # The $2.00 charge alone reaches the $2.00 ceiling, so no cell starts.
    _expect_equal(wd.main(_run_args(clone, tmp_path, "--ceiling-usd", "2")), 1, "exit")
    _expect("marker consumed", ok=not (run_dir / wd.IN_FLIGHT_FILE).exists())
    charges = (run_dir / wd.CHARGES_FILE).read_text(encoding="utf-8").splitlines()
    _expect_equal([json.loads(c)["cost_usd"] for c in charges], [2.0], "charges")


def test_a_marker_already_in_charges_is_not_counted_twice(tmp_path: Path) -> None:
    marker = {"condition": "no_skill", "rep": 0, "attempt": "a1", "cost_usd": 2.0}
    line = json.dumps(marker) + "\n"
    (tmp_path / wd.CHARGES_FILE).write_text(line, encoding="utf-8")
    (tmp_path / wd.IN_FLIGHT_FILE).write_text(line, encoding="utf-8")
    _expect("no refusal", ok=wd.reconcile_in_flight(tmp_path) is None)
    _expect("marker consumed", ok=not (tmp_path / wd.IN_FLIGHT_FILE).exists())
    charges = (tmp_path / wd.CHARGES_FILE).read_text(encoding="utf-8").splitlines()
    _expect_equal(len(charges), 1, "one charge")


@pytest.mark.parametrize("value", [True, "1", -1, float("nan"), float("inf"), None])
def test_a_marker_needs_a_real_amount(tmp_path: Path, value: Field) -> None:
    marker = {"condition": "no_skill", "cost_usd": value}
    (tmp_path / wd.IN_FLIGHT_FILE).write_text(json.dumps(marker), encoding="utf-8")
    # With no ceiling, only a cost that nobody filled in may stay unknown.
    for need_cost in {True, value is None}:
        refusal = str(wd.reconcile_in_flight(tmp_path, need_cost=need_cost))
        _expect_in(f"no valid cost_usd (found {value!r})", refusal, "refusal")
    _expect("marker kept", ok=(tmp_path / wd.IN_FLIGHT_FILE).exists())


def test_invoke_cli_keeps_the_stream_of_a_timed_out_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    init = json.dumps({"type": "system", "subtype": "init", "tools": ["Read"]})
    body = f"import sys, time\nprint({init!r}, flush=True)\ntime.sleep(30)\n"
    monkeypatch.setattr(wd, "RUN_TIMEOUT_S", 1)
    record = wd.invoke_cli(_fake_cli(tmp_path, body), tmp_path)
    _expect_equal(record["error_kind"], "timeout", "error kind")
    _expect_in('"subtype": "init"', record["stream"], "stream before the timeout")


def test_invoke_cli_keeps_the_stream_when_a_detached_tool_holds_the_pipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    init = json.dumps({"type": "system", "subtype": "init", "tools": ["Read"]})
    holder = "import time; time.sleep(4)"
    body = (
        "import subprocess, sys, time\n"
        f"print({init!r}, flush=True)\n"
        f"subprocess.Popen([sys.executable, '-c', {holder!r}], start_new_session=True)\n"
        "time.sleep(30)\n"
    )
    monkeypatch.setattr(wd, "RUN_TIMEOUT_S", 1)
    monkeypatch.setattr(wd, "DRAIN_TIMEOUT_S", 1)
    started = time.monotonic()
    record = wd.invoke_cli(_fake_cli(tmp_path, body), tmp_path)
    _expect_equal(record["error_kind"], "timeout", "error kind")
    _expect_in('"subtype": "init"', record["stream"], "partial stream kept")
    _expect("drain stops early", ok=time.monotonic() - started < wd.HELPER_TIMEOUT_S)


class _InterruptedChild:
    pid = 0

    @staticmethod
    def communicate(**_kwargs: float) -> tuple[str, str]:
        raise KeyboardInterrupt


def test_invoke_cli_kills_the_process_group_on_interrupt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    killed: list[_InterruptedChild] = []
    child = _InterruptedChild()

    def popen(*_args: str, **_kwargs: str) -> _InterruptedChild:
        return child

    monkeypatch.setattr(wd.process, "Popen", popen)
    monkeypatch.setattr(wd, "kill_group", killed.append)
    with pytest.raises(KeyboardInterrupt):
        wd.invoke_cli(["claude"], tmp_path)
    _expect_equal(killed, [child], "killed child")


# ---------------------------------------------------------------- wrong turns


def _stream(*events: JsonObject) -> str:
    return "\n".join(json.dumps(e) for e in events) + "\n"


def _tool_use(tool_id: str, name: str, tool_input: JsonObject) -> JsonObject:
    block = {"type": "tool_use", "id": tool_id, "name": name, "input": tool_input}
    return {"type": "assistant", "message": {"model": "m", "content": [block]}}


def _tool_result(tool_id: str, *, is_error: bool) -> JsonObject:
    block = {"type": "tool_result", "tool_use_id": tool_id, "is_error": is_error}
    return {"type": "user", "message": {"content": [block]}}


def _result_event(
    text: str, cost: float | None = 0.02, denials: list[str] | None = None
) -> JsonObject:
    event: JsonObject = {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "num_turns": 4,
        "result": text,
        "usage": {"output_tokens": 5},
        "permission_denials": [{"tool_use_id": d} for d in denials or []],
    }
    if cost is not None:
        event["total_cost_usd"] = cost
    return event


def test_scan_trace_counts_failed_denied_and_repeated_calls_once_each() -> None:
    text = _stream(
        _tool_use("a", "Read", {"file_path": "x"}),
        _tool_result("a", is_error=False),
        _tool_use("b", "Read", {"file_path": "x"}),
        _tool_result("b", is_error=False),
        _tool_use("c", "Bash", {"command": "rm x"}),
        _tool_result("c", is_error=True),
        _tool_use("d", "Bash", {"command": "git log"}),
        _tool_result("d", is_error=True),
        _result_event("ok", denials=["c", "e"]),
    )
    # c is both errored and denied, so it counts once; d errored; e denied.
    expected = {"failed_or_denied_calls": 3, "repeated_calls": 1, "cost_usd": 0.02}
    _expect_equal(wd.scan_trace(text), expected, "trace")


def test_scan_trace_reports_a_missing_cost_as_none() -> None:
    trace = wd.scan_trace(_stream(_result_event("ok", cost=None)))
    _expect("cost is None", ok=trace["cost_usd"] is None)


@pytest.mark.parametrize(
    ("answer", "valid"),
    [({"top": ["a"]}, True), ({"top": "a"}, False), ({"other": ["a"]}, False), (None, False)],
)
def test_wrong_turns_adds_an_invalid_answer(answer: JsonObject | None, *, valid: bool) -> None:
    _expect_equal(wd.answer_is_valid({"answer_key": "top"}, answer), valid, "validity")
    trace = {"failed_or_denied_calls": 2, "repeated_calls": 1}
    total, detail = wd.wrong_turns(trace, answer_valid=valid, helper_failures=1)
    _expect_equal(detail["invalid_answer"], int(not valid), "invalid_answer term")
    _expect_equal(total, 4 + int(not valid), "total")


def _fake_cli(tmp_path: Path, body: str) -> list[str]:
    fake = tmp_path / "fake_claude.py"
    fake.write_text(body, encoding="utf-8")
    return [sys.executable, str(fake)]


def test_invoke_cli_reads_a_stream_from_a_fake_cli(tmp_path: Path) -> None:
    stream = _stream(
        _tool_use("a", "Read", {"file_path": "x"}),
        _tool_result("a", is_error=True),
        _result_event('```json\n{"top": []}\n```'),
    )
    command = _fake_cli(tmp_path, f"import sys\nsys.stdout.write({stream!r})\n")
    record = wd.invoke_cli(command, tmp_path)
    _expect("not an error", ok=not record["is_error"])
    _expect_equal((record["cost_usd"], record["num_turns"]), (0.02, 4), "cost and turns")
    _expect_equal(record["trace"]["failed_or_denied_calls"], 1, "failed calls")
    _expect_equal(record["observed_models"], ["m"], "observed models")


def test_invoke_cli_marks_a_stream_without_a_result_as_an_error(tmp_path: Path) -> None:
    record = wd.invoke_cli(_fake_cli(tmp_path, "print('{}')\n"), tmp_path)
    _expect("is an error", ok=record["is_error"])
    _expect_equal(record["error_kind"], "cli_error", "error kind")


# ---------------------------------------------------------------- pipeline_hybrid


def test_pipeline_runs_fixed_helpers_then_one_tool_less_sub_step(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _checkout(tmp_path)
    skill = root / ".claude" / "skills" / "plan"
    skill.mkdir(parents=True)
    source = "Migrated from `.claude/commands/plan.md`."
    (skill / "SKILL.md").write_text(f"one\n{source}\n", encoding="utf-8")
    task = REAL["tasks"][0]
    findings = {"findings": [{"file": ".claude/skills/plan/SKILL.md", "line": 2, "path": "p"}]}
    helper_calls: list[list[str]] = []
    cli_calls: list[list[str]] = []

    def fake_helper(argv: list[str], _checkout: Path) -> JsonObject:
        helper_calls.append(argv)
        return {"returncode": 1, "stdout": json.dumps(findings), "stderr": ""}

    def fake_cli(command: list[str], _checkout: Path) -> JsonObject:
        cli_calls.append(command)
        return _cli_result(_gold_answer(task))

    monkeypatch.setattr(wd, "run_helper", fake_helper)
    monkeypatch.setattr(wd, "invoke_cli", fake_cli)
    record = wd.run_cell(root, REAL, task, "pipeline_hybrid", "m")
    script = wd.HELPER_SCRIPTS["bootstrap_mine"]
    args = ["claims", "--repo", ".", "--rev", "HEAD", ".claude/skills/plan/SKILL.md"]
    _expect_equal(helper_calls, [["python3", script, *args]], "helper argv")
    _expect_equal(len(cli_calls), 1, "model calls")
    command = cli_calls[0]
    _expect_equal(command[command.index("--tools") + 1], "", "--tools value")
    _expect("no allowlist", ok="--allowedTools" not in command)
    _expect_in(wd.SUBSTEP_PREAMBLE, command[2], "sub-step preamble")
    _expect_in(task["pipeline_steps"][-1]["model"], command[2], "step instruction")
    _expect_in(source, command[2], "attached source line")
    _expect("helper step ok", ok=record["steps"][0]["ok"])
    _expect_equal((record["score"]["f1"], record["wrong_turns"]), (1.0, 0), "score")


def _failing_helper(_argv: list[str], _checkout: Path) -> JsonObject:
    return {"returncode": 2, "stdout": "", "stderr": "bad"}


def test_pipeline_counts_a_failed_helper_as_a_wrong_turn_and_still_answers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prompts: list[str] = []

    def fake_cli(command: list[str], _checkout: Path) -> JsonObject:
        prompts.append(command[2])
        return _cli_result("no json here")

    monkeypatch.setattr(wd, "run_helper", _failing_helper)
    monkeypatch.setattr(wd, "invoke_cli", fake_cli)
    record = wd.run_cell(_checkout(tmp_path), REAL, REAL["tasks"][1], "pipeline_hybrid", "m")
    _expect_in("FAILED (exit 2): bad", prompts[0], "failure text")
    detail = record["wrong_turn_detail"]
    _expect_equal((detail["helper_failures"], detail["invalid_answer"]), (1, 1), "terms")
    _expect_equal((record["wrong_turns"], record["score"]["f1"]), (2, 0.0), "totals")


def test_helper_argv_refuses_a_glob_that_matches_nothing(tmp_path: Path) -> None:
    step = {"helper": "bootstrap_mine", "args": ["claims", "nothing/*/SKILL.md"]}
    with pytest.raises(ValueError, match="matches nothing"):
        wd.helper_argv(step, tmp_path)


def test_attach_source_lines_skips_paths_outside_the_checkout(tmp_path: Path) -> None:
    (tmp_path / "secret.md").write_text("secret\n", encoding="utf-8")
    root = tmp_path / "clone"
    root.mkdir()
    data = {"findings": [{"file": "../secret.md", "line": 1}]}
    out = json.loads(wd.attach_source_lines(json.dumps(data), root))
    _expect("no source line from outside", ok="source_line" not in out["findings"][0])


def test_attach_source_lines_returns_non_json_unchanged(tmp_path: Path) -> None:
    _expect_equal(wd.attach_source_lines("not json", tmp_path), "not json", "passthrough")


# ---------------------------------------------------------------- score


def _record(
    condition: str, task_id: str, *, wrong: int = 0, gold: bool = True, **overrides: Field
) -> JsonObject:
    spec = _task(task_id)
    record: JsonObject = {
        "run_id": "r1",
        "condition": condition,
        "task": task_id,
        "rep": 0,
        "model": wd.DEFAULT_MODEL,
        "checkout_head": BASE,
        "result": "",
        "answer": {spec["answer_key"]: spec["gold"] if gold else []},
        "score": {},
        "wrong_turns": wrong,
        "wrong_turn_detail": {term: wrong if term == "repeated_calls" else 0 for term in TERMS},
        "num_turns": 3,
        "cost_usd": 0.01,
        "output_tokens": 1,
        "wall_s": 1.0,
        "is_error": False,
        "observed_models": OBSERVED,
        "inputs_sha": wd.inputs_sha(REAL),
        "login_source": "stored-login",
    }
    return record | overrides


def _matrix(overrides: dict[str, JsonObject] | None = None, rep: int = 0) -> list[JsonObject]:
    empty: dict[str, JsonObject] = {c: {} for c in wd.CONDITIONS}
    extra = empty | (overrides or {})
    return [_record(c, t, rep=rep, **extra[c]) for t in TASK_IDS for c in wd.CONDITIONS]


def _score(tmp_path: Path, records: list[JsonObject]) -> tuple[int, Path]:
    _write_prior(tmp_path, *records)
    roots = ["--runs-root", str(tmp_path / "runs"), "--reports-root", str(tmp_path / "reports")]
    code = wd.main(["score", "--run-id", "r1", *roots])
    return code, tmp_path / "reports" / "r1"


def _report(out: Path) -> JsonObject:
    report: JsonObject = json.loads((out / "report.json").read_text(encoding="utf-8"))
    return report


def _markdown(out: Path) -> str:
    return (out / "REPORT.md").read_text(encoding="utf-8")


def test_score_marks_falsified_when_agent_hybrid_scores_lower(tmp_path: Path) -> None:
    code, out = _score(tmp_path, _matrix({"agent_hybrid": {"gold": False}}))
    _expect_equal((code, _report(out)["verdict"]), (0, "FALSIFIED"), "exit and verdict")
    _expect_in("**Verdict: FALSIFIED**", _markdown(out), "verdict line")
    _expect_in("agent_hybrid macro F1 0.0 < pipeline_hybrid 1.0", _markdown(out), "reason")


def test_score_marks_falsified_on_more_wrong_turns_alone(tmp_path: Path) -> None:
    _, out = _score(tmp_path, _matrix({"agent_hybrid": {"wrong": 2}}))
    report = _report(out)
    _expect_equal(report["verdict"], "FALSIFIED", "verdict")
    reasons = ["agent_hybrid macro wrong turns 2.0 > pipeline_hybrid 0.0"]
    _expect_equal(report["verdict_reasons"], reasons, "reasons")


def test_report_breaks_wrong_turns_down_by_term(tmp_path: Path) -> None:
    _, out = _score(tmp_path, _matrix({"agent_hybrid": {"wrong": 2}}))
    macro = _report(out)["macro"]
    pair = (
        macro["agent_hybrid"]["wt_repeated_calls"],
        macro["pipeline_hybrid"]["wt_repeated_calls"],
    )
    _expect_equal(pair, (2.0, 0.0), "repeated_calls term")
    _expect_in("## Macro wrong turns by term", _markdown(out), "terms table")


def test_score_marks_supported_when_agent_hybrid_wins(tmp_path: Path) -> None:
    miss: JsonObject = {"gold": False}
    code, out = _score(tmp_path, _matrix({"no_skill": miss, "map": miss, "gps": miss}))
    _expect_equal((code, _report(out)["verdict"]), (0, "SUPPORTED"), "exit and verdict")


def test_score_is_inconclusive_when_a_baseline_ties(tmp_path: Path) -> None:
    _, out = _score(tmp_path, _matrix())
    _expect_equal(_report(out)["verdict"], "INCONCLUSIVE", "verdict")


def test_score_regrades_stored_answers_against_gold(tmp_path: Path) -> None:
    records = [r | {"score": {"precision": 0.0, "recall": 0.0, "f1": 0.0}} for r in _matrix()]
    _, out = _score(tmp_path, records)
    _expect_equal(_report(out)["macro"]["agent_hybrid"]["f1"], 1.0, "regraded F1")


def test_score_exits_1_and_is_inconclusive_on_an_incomplete_matrix(tmp_path: Path) -> None:
    code, out = _score(tmp_path, [r for r in _matrix() if r["condition"] != "gps"])
    report = _report(out)
    _expect_equal((code, report["verdict"]), (1, "INCONCLUSIVE"), "exit and verdict")
    _expect(f"{TASK_IDS[0]}/gps missing", ok=f"{TASK_IDS[0]}/gps" in report["missing_cells"])


def test_score_exits_1_when_a_cell_errored(tmp_path: Path) -> None:
    second = _matrix({"map": {"is_error": True, "error_kind": "cli_error"}}, rep=1)
    code, out = _score(tmp_path, [*_matrix(), *second])
    _expect_equal((code, _report(out)["errors"]), (1, len(TASK_IDS)), "exit and errors")


def test_errored_cells_keep_the_verdict_inconclusive(tmp_path: Path) -> None:
    miss: JsonObject = {"gold": False}
    errored = _matrix({"agent_hybrid": {"is_error": True, "error_kind": "cli_error"}}, rep=1)
    winning = _matrix({"no_skill": miss, "map": miss, "gps": miss})
    _, out = _score(tmp_path, [*winning, *errored])
    _expect_equal(_report(out)["verdict"], "INCONCLUSIVE", "verdict")


def test_verdict_compares_unrounded_means() -> None:
    row: JsonObject = {"f1": 2 / 105, "wrong_turns": 0.0}
    agent: JsonObject = {"f1": 2 / 106, "wrong_turns": 0.0}
    baseline: JsonObject = {"f1": 0.0, "wrong_turns": 0.0}
    macro = {"agent_hybrid": agent, "pipeline_hybrid": row, "no_skill": baseline}
    macro |= {"map": baseline, "gps": baseline}
    label, reasons = wd.verdict(macro, complete=True)
    _expect_equal(label, "FALSIFIED", "verdict")
    _expect_in("0.018868 < pipeline_hybrid 0.019048", reasons[0], "reason digits")


def test_report_json_rounds_means_to_three_places(tmp_path: Path) -> None:
    records = _matrix()
    records[0]["num_turns"] = 1
    records[5]["num_turns"] = 2
    _, out = _score(tmp_path, records)
    row = _report(out)["macro"][records[0]["condition"]]
    turns = row["turns"]
    _expect_equal(turns, round(turns, 3), "rounded mean")


@pytest.mark.parametrize(
    ("override", "message"),
    [
        ({"model": "other"}, "mix models"),
        ({"checkout_head": "e" * 40}, "mix checkouts"),
        ({"observed_models": ["claude-other-1"]}, "observed different models"),
    ],
)
def test_score_refuses_confounded_runs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], override: JsonObject, message: str
) -> None:
    odd = _record("pipeline_hybrid", TASK_IDS[-1], rep=1, **override)
    code, out = _score(tmp_path, [*_matrix(), *_matrix(rep=1)[:-1], odd])
    _expect_equal((code, out.exists()), (2, False), "exit and report")
    _expect_in(message, capsys.readouterr().err, "refusal")


def test_score_refuses_duplicate_records(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _ = _score(tmp_path, [*_matrix(), *_matrix()])
    _expect_equal(code, 2, "exit")
    _expect_in("duplicate records", capsys.readouterr().err, "refusal")


def test_score_refuses_mixed_login_sources(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = _matrix()
    records[0]["login_source"] = "env-oauth-token"
    _expect_equal(_score(tmp_path, records)[0], 2, "exit")
    _expect_in("mix login sources", capsys.readouterr().err, "refusal")


def test_score_refuses_unequal_reps(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code, _ = _score(tmp_path, [*_matrix(), _record("map", TASK_IDS[0], rep=1)])
    _expect_equal(code, 2, "exit")
    _expect_in("unequal reps", capsys.readouterr().err, "refusal")


def test_score_refuses_runs_on_a_checkout_other_than_base_commit(tmp_path: Path) -> None:
    records = [r | {"checkout_head": "e" * 40} for r in _matrix()]
    _expect_equal(_score(tmp_path, records)[0], 2, "exit")


def test_score_ignores_records_without_an_observed_model(tmp_path: Path) -> None:
    records = _matrix()
    records[0]["observed_models"] = []
    _expect_equal(_score(tmp_path, records)[0], 0, "exit")


def test_score_refuses_runs_from_other_task_inputs(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    records = [r | {"inputs_sha": "0" * 16} for r in _matrix()]
    _expect_equal(_score(tmp_path, records)[0], 2, "exit")
    _expect_in("task inputs", capsys.readouterr().err, "refusal")


@pytest.mark.parametrize("value", ["1", True, -1, 1.5])
def test_score_refuses_a_wrong_turn_term_that_is_not_a_count(tmp_path: Path, value: Field) -> None:
    records = _matrix()
    records[0]["wrong_turn_detail"]["repeated_calls"] = value
    _expect_equal(_score(tmp_path, records)[0], 2, "exit")


@pytest.mark.parametrize("field", ["wrong_turns", "wrong_turn_detail", "run_id", "inputs_sha"])
def test_score_refuses_a_malformed_record(tmp_path: Path, field: str) -> None:
    records = _matrix()
    del records[0][field]
    _expect_equal(_score(tmp_path, records)[0], 2, "exit")


def test_report_markdown_has_no_unicode_dashes(tmp_path: Path) -> None:
    _, out = _score(tmp_path, _matrix({"agent_hybrid": {"gold": False}}))
    text = _markdown(out)
    _expect("no em or en dash", ok="\u2014" not in text and "\u2013" not in text)
