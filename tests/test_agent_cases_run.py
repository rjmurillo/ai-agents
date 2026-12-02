"""`evals/agents/run.py` builds one scratch root per agent and selects the agent by settings."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest
import yaml

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> ModuleType:
    """Load one runner file under the repo root as a module.

    Args:
        name: Module name to register the spec under.
        relative: Path of the runner file relative to the repo root.

    Returns:
        The loaded module.

    Raises:
        ImportError: The file has no import spec.
    """
    path = REPO / relative
    spec = importlib.util.spec_from_file_location(name, path)
    if not (spec and spec.loader):
        msg = f"cannot load {path}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


run = _load("agent_cases_run", "evals/agents/run.py")


@pytest.fixture(autouse=True)
def _owner_read_given(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the runner. `test_agent_cases_owner_read.py` covers the refusals."""
    monkeypatch.setattr(run, "owner_read_refusal", lambda *_args, **_kwargs: "")


def _repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    manifest = repo / "src/claude/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    for agent in ("qa", "critic", "orphan"):
        (repo / f"src/claude/agents/{agent}.md").parent.mkdir(parents=True, exist_ok=True)
        (repo / f"src/claude/agents/{agent}.md").write_text("agent", encoding="utf-8")
    for agent, case in (("qa", "verdict-S1"), ("qa", "verdict-S2"), ("critic", "verdict-S1")):
        case_dir = repo / "evals/agents" / agent / case
        (case_dir / "graders").mkdir(parents=True)
        (case_dir / "prompt.md").write_text("p", encoding="utf-8")
        (case_dir / "graders/g.md").write_text("g", encoding="utf-8")
    trust = repo / "evals/agents/_trust"
    (trust / "cases/oracle").mkdir(parents=True)
    (trust / "cases/oracle/prompt.md").write_text("p", encoding="utf-8")
    (trust / "agents").mkdir()
    (trust / "agents/zz-probe.md").write_text("probe", encoding="utf-8")
    return repo


def _settings(root: Path) -> dict[str, str]:
    return json.loads((root / "settings.json").read_text(encoding="utf-8"))


def test_root_selects_the_agent_and_stages_only_its_cases(tmp_path: Path) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa")
    if _settings(root) != {"agent": "qa"}:
        pytest.fail(f"settings {_settings(root)}, expected agent qa")
    if not (root / "evals/qa/verdict-S1/graders/g.md").is_file():
        pytest.fail("qa/verdict-S1 grader was not staged")
    if not (root / "evals/qa/verdict-S2/prompt.md").is_file():
        pytest.fail("qa/verdict-S2 prompt was not staged")
    if (root / "evals/critic").exists():
        pytest.fail("critic cases were staged for the qa root")
    if (root / "evals/_trust").exists():
        pytest.fail("trust cases were staged for the qa root")


@pytest.mark.skipif(sys.platform == "win32", reason="a symlink needs Developer Mode on Windows")
@pytest.mark.parametrize("trust", [False, True])
def test_stager_refuses_nonregular_plugin_inputs(tmp_path: Path, trust: bool) -> None:
    repo = _repo(tmp_path)
    (repo / "src/claude/link.md").symlink_to(repo / "src/claude/agents/qa.md")
    work = tmp_path / "work"
    builder = run.build_trust_root if trust else run.build_agent_root
    args = (repo, work) if trust else (repo, work, "qa")
    with pytest.raises(ValueError, match="non-regular inputs"):
        builder(*args)


def test_only_keeps_the_named_cases(tmp_path: Path) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", only=["qa/verdict-S2"])
    if not (root / "evals/qa/verdict-S2/prompt.md").is_file():
        pytest.fail("the named case qa/verdict-S2 was pruned")
    if (root / "evals/qa/verdict-S1").exists():
        pytest.fail("qa/verdict-S1 survived the --only prune")


def test_only_naming_no_case_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="names no case"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", only=["qa/verdict-S9"])


def test_unknown_agent_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no agent file"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "nope")


def test_agent_without_case_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="no case directory"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", "orphan")


def test_a_work_dir_inside_the_repo_is_refused(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    with pytest.raises(ValueError, match="outside the repository"):
        run.build_agent_root(repo, repo / "work", "qa")


def test_an_existing_plugin_settings_file_keeps_its_other_keys(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "src/claude/settings.json").write_text('{"keep": 1, "agent": "old"}', encoding="utf-8")
    root = run.build_agent_root(repo, tmp_path / "work", "critic")
    written = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    if written != {"keep": 1, "agent": "critic"}:
        pytest.fail(f"settings {written}, expected keep=1 and agent=critic")


def test_trust_root_copies_the_probe_agent_and_selects_it(tmp_path: Path) -> None:
    root = run.build_trust_root(_repo(tmp_path), tmp_path / "work")
    if _settings(root) != {"agent": "zz-probe"}:
        pytest.fail(f"settings {_settings(root)}, expected agent zz-probe")
    probe = (root / "agents/zz-probe.md").read_text(encoding="utf-8")
    if probe != "probe":
        pytest.fail(f"probe agent text {probe!r}, expected 'probe'")
    if not (root / "evals/oracle/prompt.md").is_file():
        pytest.fail("the trust oracle case was not staged")


def _argv(tmp_path: Path, *head: str, tail: tuple[str, ...] = ()) -> list[str]:
    cost = ["--max-cost-usd", "1.00", "--judge-model", "haiku"]
    rest = ["--stage", "0", "--kind", "trust", "--dry-run"]
    return [*head, "--out", str(tmp_path / "work"), *cost, *rest, *tail]


def test_dry_run_prints_the_guarded_command_and_writes_no_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    ledger = REPO / "evals/skills/ledger.jsonl"
    before = ledger.read_bytes()
    code = run.main(_argv(tmp_path, "--agent", "qa", tail=("--", "--runs", "1")))
    printed = capsys.readouterr().out
    if code != 0:
        pytest.fail(f"exit {code}, expected 0")
    if "--no-publish" not in printed:
        pytest.fail(f"--no-publish missing from {printed!r}")
    if "--trust-plugin" not in printed:
        pytest.fail(f"--trust-plugin missing from {printed!r}")
    if "--runs 1" not in printed:
        pytest.fail(f"--runs 1 missing from {printed!r}")
    if ledger.read_bytes() != before:
        pytest.fail("a dry run changed evals/skills/ledger.jsonl")
    if _settings(tmp_path / "work/root") != {"agent": "qa"}:
        pytest.fail(f"settings {_settings(tmp_path / 'work/root')}, expected agent qa")


def test_a_second_run_on_the_same_out_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    first = run.main(_argv(tmp_path, "--agent", "qa"))
    if first != 0:
        pytest.fail(f"first run exit {first}, expected 0")
    second = run.main(_argv(tmp_path, "--agent", "qa"))
    if second != run.EXIT_CONFIG:
        pytest.fail(f"second run exit {second}, expected {run.EXIT_CONFIG}")
    err = capsys.readouterr().err
    if "pass a new --out" not in err:
        pytest.fail(f"'pass a new --out' missing from {err!r}")


def test_the_skills_runner_default_ledger_stays_the_skills_ledger() -> None:
    """The wrapper passes its own ledger path in, so the runner default is not moved."""
    runner = _load("skills_run_ledger_path", "evals/skills/run.py")
    if runner.LEDGER != REPO / "evals/skills/ledger.jsonl":
        pytest.fail(f"runner ledger {runner.LEDGER}, expected evals/skills/ledger.jsonl")


def test_a_pass_appends_one_labeled_line_to_the_agent_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Not a dry run: the host call is replaced; the line goes to evals/agents/ledger.jsonl."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    ledger = tmp_path / "repo/evals/agents/ledger.jsonl"
    host_calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: bool | float | str) -> SimpleNamespace:
        host_calls.append(list(cmd))
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    runner = _load("skills_run_stub", "evals/skills/run.py")
    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    argv = [a for a in _argv(tmp_path, "--agent", "qa") if a != "--dry-run"]
    code = run.main(argv)
    if code != 0:
        pytest.fail(f"exit {code}, expected 0")
    if len(host_calls) != 1:
        pytest.fail(f"{len(host_calls)} host calls, expected 1")
    if host_calls[0][:3] != ["claude", "plugin", "eval"]:
        pytest.fail(f"host command starts {host_calls[0][:3]}, expected claude plugin eval")
    if "--no-publish" not in host_calls[0]:
        pytest.fail(f"--no-publish missing from host command {host_calls[0]}")
    lines = ledger.read_text(encoding="utf-8").splitlines()
    if len(lines) != 1:
        pytest.fail(f"{len(lines)} ledger lines, expected 1")
    entry = json.loads(lines[0])
    if entry["skill"] != "agent:qa":
        pytest.fail(f"ledger label {entry['skill']!r}, expected 'agent:qa'")
    # The fake host writes no result JSON, so the wrapper logs the ceiling as the cost.
    if entry["cost_usd"] != pytest.approx(1.0):
        pytest.fail(f"cost_usd {entry['cost_usd']}, expected 1.0")
    if entry["cumulative_usd"] != pytest.approx(1.0):
        pytest.fail(f"cumulative_usd {entry['cumulative_usd']}, expected 1.0")


TRUST_RESULT = REPO / "tests/fixtures/agent_trust/agents-trust-1.result.json"
HOST_FAILURE = 3
_PASS_FLAG = re.compile(r'"passed": (?:true|false)')
_INVERTED = {'"passed": true': '"passed": false', '"passed": false': '"passed": true'}


def _trust_result(*, swap: bool = False, drop: str = "", partial: bool = False) -> str:
    """The recorded result of the paid pass `agents-trust-1`, with one optional change.

    Args:
        swap: Invert each pass flag, which is the result of a pass with no agent selected.
        drop: Name of one case to remove.
        partial: Mark the result as partial.

    Returns:
        The result file text.
    """
    result = json.loads(TRUST_RESULT.read_text(encoding="utf-8"))
    cases = [case for case in result["cases"] if case["name"] != drop]
    text = json.dumps({**result, "partial": partial, "cases": cases})
    return _PASS_FLAG.sub(lambda flag: _INVERTED[flag.group(0)], text) if swap else text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (_trust_result(), 0),
        (_trust_result(swap=True), 1),
        (_trust_result(drop="trust.oracle"), 1),
        (_trust_result(drop="trust.known-bad"), 1),
        (_trust_result(partial=True), 3),
        ("not json", 3),
        ("[]", 3),
    ],
)
def test_trust_exit_reads_the_scores_from_the_result_file(
    tmp_path: Path, text: str, expected: int
) -> None:
    """Exit 0 needs oracle 1 and known-bad 0; the first row is the recorded healthy pass."""
    path = tmp_path / "result.json"
    path.write_text(text, encoding="utf-8")
    code = run.trust_exit(path)
    if code != expected:
        pytest.fail(f"exit {code}, expected {expected}")


def test_trust_exit_without_a_result_file_is_a_host_failure(tmp_path: Path) -> None:
    code = run.trust_exit(tmp_path / "result.json")
    if code != HOST_FAILURE:
        pytest.fail(f"exit {code}, expected {HOST_FAILURE}")


def test_the_trust_case_names_match_the_case_files() -> None:
    """`trust_exit` selects the two cases by name, so the names must be the ones on disk."""
    for name, case in ((run.TRUST_ORACLE, "oracle"), (run.TRUST_KNOWN_BAD, "known-bad")):
        prompt = REPO / "evals/agents/_trust/cases" / case / "prompt.md"
        head = yaml.safe_load(prompt.read_text(encoding="utf-8").split("---")[1])
        if head["name"] != name:
            pytest.fail(f"{prompt}: name {head['name']!r}, expected {name!r}")


@pytest.mark.parametrize(("swap", "expected"), [(False, 0), (True, 1)])
def test_a_trust_pass_exit_code_follows_the_scores_not_the_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, swap: bool, expected: int
) -> None:
    """The host exits 1 on a healthy trust pass, because the known-bad case must fail."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))

    def fake_run(cmd: list[str], **_kwargs: bool | float | str) -> SimpleNamespace:
        out = Path(cmd[cmd.index("--output-dir") + 1])
        (out / "result.json").write_text(_trust_result(swap=swap), encoding="utf-8")
        return SimpleNamespace(returncode=1, stdout="", stderr="")

    runner = _load("skills_run_trust_stub", "evals/skills/run.py")
    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    code = run.main([a for a in _argv(tmp_path, "--trust") if a != "--dry-run"])
    if code != expected:
        pytest.fail(f"exit {code}, expected {expected}")


@pytest.mark.parametrize("state", ["no-result", "healthy-result", "stuck-result"])
@pytest.mark.parametrize("head", [("--trust",), ("--agent", "qa")], ids=["trust", "agent"])
def test_a_host_timeout_exits_3_and_logs_the_ceiling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: tuple[str, ...], *, state: str
) -> None:
    """A timed out host is a host failure even when its healthy result file cannot move aside."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    runner = _load(f"skills_run_timeout_stub_{head[0][2:]}_{state}", "evals/skills/run.py")
    real = runner.subprocess
    if state == "stuck-result":  # A directory at the target path makes the rename fail.
        (tmp_path / "work/result.timeout.json").mkdir(parents=True)

    def fake_run(cmd: list[str], **kwargs: bool | float | str) -> SimpleNamespace:
        if state != "no-result":
            (tmp_path / "work/result.json").write_text(_trust_result(), encoding="utf-8")
        raise real.TimeoutExpired(cmd, float(kwargs["timeout"]), output=b"partial")

    fake = SimpleNamespace(**{**vars(real), "run": fake_run})
    monkeypatch.setattr(runner, "subprocess", fake)
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    code = run.main([a for a in _argv(tmp_path, *head) if a != "--dry-run"])
    e = json.loads((tmp_path / "repo/evals/agents/ledger.jsonl").read_text(encoding="utf-8"))
    reason, stuck = str(e["partial_reason"]), state == "stuck-result"
    timed_out = code == run.EXIT_EXTERNAL and e["partial"] and reason.startswith("host timeout")
    if e["cost_usd"] != pytest.approx(1.0) or e["exit_code"] is not None or not timed_out:
        pytest.fail(f"exit {code}, ledger {e}; expected 3 and a partial 1.0 ceiling")
    left = ("not set aside" in reason) == stuck == (tmp_path / "work/result.json").exists()
    kept = left and (tmp_path / "work/result.timeout.json").exists() == (state != "no-result")
    if (tmp_path / "work/stdout.txt").read_text(encoding="utf-8") != "partial" or not kept:
        pytest.fail(f"{state}: partial output, result files, or reason {reason!r} is wrong")


def _no_runner() -> None:
    """Stand-in for `run._skills_run`: a refused command must not load the runner."""
    pytest.fail("the wrapper loaded the runner for a refused command")


@pytest.mark.parametrize(
    "flag",
    [
        ["--skill", "autoplan"],
        ["--skill=autoplan"],
        ["--ski", "autoplan"],
        ["--skil=autoplan"],
        ["--sk=autoplan"],
    ],
)
def test_a_ledger_label_from_the_caller_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, flag: list[str]
) -> None:
    """The `agent:<name>` label separates agent passes in the shared ledger.

    The runner parser reads `--ski` as `--skill`, so a prefix must not pass the refusal.
    """
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    code = run.main(_argv(tmp_path, "--agent", "qa", *flag))
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")
    if (tmp_path / "work/root").exists():
        pytest.fail("the wrapper built a root for a refused command")


@pytest.mark.parametrize(
    ("full", "short"),
    [("--out", "--ou"), ("--out", "--o"), ("--dry-run", "--dry"), ("--dry-run", "--d")],
)
def test_a_prefix_of_an_option_the_wrapper_reads_is_a_config_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    full: str,
    short: str,
) -> None:
    """With `--ou` the wrapper saw no `--out`, so a trust pass skipped the result check."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    argv = [short if arg == full else arg for arg in _argv(tmp_path, "--trust")]
    code = run.main(argv)
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")
    message = capsys.readouterr().err
    if f"write {short} in full" not in message:
        pytest.fail(f"the message does not name {short}: {message!r}")


@pytest.mark.parametrize(
    "tail",
    [("--note=--o",), ("--only", "qa/verdict-S1"), ("--", "--sk", "a", "--o")],
)
def test_option_values_and_host_flags_are_not_refused_as_prefixes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tail: tuple[str, ...]
) -> None:
    """The refusal reads option names before `--` only; tokens after it go to the host."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, "--agent", "qa", tail=tail))
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected {run.EXIT_OK}")


def test_a_trust_pass_refuses_an_out_that_holds_an_old_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A host that writes nothing must not get exit 0 from the result of an earlier pass."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    monkeypatch.setattr(run, "_skills_run", _no_runner)
    out = tmp_path / "work"
    out.mkdir()
    (out / "result.json").write_text(_trust_result(), encoding="utf-8")
    code = run.main([a for a in _argv(tmp_path, "--trust") if a != "--dry-run"])
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")
    if (out / "root").exists():
        pytest.fail("the wrapper built a root for a refused command")


@pytest.mark.parametrize("head", [("--trust",), ("--agent", "qa")])
def test_a_dry_run_does_not_refuse_an_old_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: tuple[str, ...]
) -> None:
    """A dry run reads no result file, so an old one is not a reason to refuse it."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    out = tmp_path / "work"
    out.mkdir()
    (out / "result.json").write_text(_trust_result(), encoding="utf-8")
    code = run.main(_argv(tmp_path, *head))
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected {run.EXIT_OK}")


@pytest.mark.parametrize("name", ["../qa", "qa/../critic", ".qa", "q a", ""])
def test_an_agent_name_that_is_not_a_plain_file_name_is_refused(tmp_path: Path, name: str) -> None:
    with pytest.raises(ValueError, match="bad agent name"):
        run.build_agent_root(_repo(tmp_path), tmp_path / "work", name)


def test_trust_dry_run_selects_the_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, "--trust"))
    if code != 0:
        pytest.fail(f"exit {code}, expected 0")
    printed = capsys.readouterr().out
    if "--no-publish" not in printed:
        pytest.fail(f"--no-publish missing from {printed!r}")
    if _settings(tmp_path / "work/root") != {"agent": "zz-probe"}:
        pytest.fail(f"settings {_settings(tmp_path / 'work/root')}, expected agent zz-probe")


@pytest.mark.parametrize("head", [["--agent", "qa", "--trust"], []])
def test_agent_and_trust_together_or_neither_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, head: list[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, *head))
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")


def test_unknown_agent_through_the_cli_is_a_config_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, "--agent", "nope"))
    if code != run.EXIT_CONFIG:
        pytest.fail(f"exit {code}, expected {run.EXIT_CONFIG}")


def test_trust_cases_on_disk_are_well_formed() -> None:
    trust = REPO / "evals/agents/_trust"
    probe = (trust / "agents/zz-probe.md").read_text(encoding="utf-8")
    if "name: zz-probe" not in probe:
        pytest.fail("probe agent has no 'name: zz-probe' line")
    if "description: " not in probe:
        pytest.fail("probe agent has no description line")
    if "PROBE-7Q4-ZEBRA" not in probe:
        pytest.fail("probe agent does not carry the PROBE-7Q4-ZEBRA marker")
    for case, match in (("oracle", "contains"), ("known-bad", "not_contains")):
        head = (trust / "cases" / case / "prompt.md").read_text(encoding="utf-8").split("---")[1]
        model = yaml.safe_load(head)["model"]
        if model != "haiku":
            pytest.fail(f"{case} model {model!r}, expected 'haiku'")
        (grader,) = (trust / "cases" / case / "graders").glob("*.md")
        spec = yaml.safe_load(grader.read_text(encoding="utf-8").split("---")[1])
        got = (spec["pattern"], spec["match"], spec["arm"], spec["target"])
        want = ("PROBE-7Q4-ZEBRA", match, "both", "last_message")
        if got != want:
            pytest.fail(f"{case} pattern, match, arm, target {got}, expected {want}")
