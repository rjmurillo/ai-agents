"""`evals/agents/run.py --mechanism-probe` stages and runs the agent probe root.

ADR-057 Amendment 2026-12-01 item 5: the probe root is the staged agent root with the agent file
kept and the `agent` key removed from `settings.json`. The pass stores the same classed aggregate
as an `--agent` pass, so `skillopt trust probe --agent` can score it. No test calls the host.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO = Path(__file__).resolve().parents[1]


def _load(name: str, relative: str) -> ModuleType:
    """A fresh module object for *relative*, so each test can patch its own copy.

    Returns:
        The executed module.

    Raises:
        ImportError: The file has no import spec.
    """
    found = importlib.util.spec_from_file_location(name, REPO / relative)
    if not (found and found.loader):
        raise ImportError(relative)
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


run = _load("agent_cases_probe", "evals/agents/run.py")
CASES = ("verdict-S1", "verdict-S2", "verdict-S3")
HOST_FIXTURE = REPO / "tests/fixtures/agent_trust/agents-trust-1.result.json"


@pytest.fixture
def owner_reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, bool]]:
    """Record each owner-read check and give the read. Refusals are tested on their own.

    Returns:
        The recorded `(agent, trust)` calls.
    """
    calls: list[tuple[str | None, bool]] = []

    def given(_repo: Path, agent: str | None, *, trust: bool) -> str:
        calls.append((agent, trust))
        return ""

    monkeypatch.setattr(run, "owner_read_refusal", given)
    return calls


def _repo(tmp_path: Path, settings: str | None = None) -> Path:
    repo = tmp_path / "repo"
    manifest = repo / "src/claude/.claude-plugin/plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("{}", encoding="utf-8")
    if settings is not None:
        (repo / "src/claude/settings.json").write_text(settings, encoding="utf-8")
    for agent in ("qa", "critic"):
        (repo / f"src/claude/agents/{agent}.md").parent.mkdir(parents=True, exist_ok=True)
        (repo / f"src/claude/agents/{agent}.md").write_text(f"{agent} agent", encoding="utf-8")
    for case in CASES:
        case_dir = repo / "evals/agents/qa" / case
        (case_dir / "graders").mkdir(parents=True)
        (case_dir / "prompt.md").write_text("p", encoding="utf-8")
        (case_dir / "graders/g.md").write_text("g", encoding="utf-8")
    return repo


def _settings(root: Path) -> dict[str, int | str]:
    return json.loads((root / "settings.json").read_text(encoding="utf-8"))


def _argv(tmp_path: Path, *head: str, dry_run: bool = False) -> list[str]:
    cost = ["--max-cost-usd", "1.00", "--judge-model", "haiku", "--stage", "0", "--kind", "trust"]
    return [*head, "--out", str(tmp_path / "work"), *cost, *(["--dry-run"] if dry_run else [])]


# --------------------------------------------------------------------------- #
# Staging
# --------------------------------------------------------------------------- #
def test_the_probe_root_drops_the_agent_key_and_keeps_the_agent_file_and_cases(
    tmp_path: Path,
) -> None:
    root = run.build_agent_root(_repo(tmp_path), tmp_path / "work", "qa", select=False)
    if "agent" in _settings(root):
        pytest.fail(f"probe root settings {_settings(root)} still select an agent")
    if (root / "agents/qa.md").read_text(encoding="utf-8") != "qa agent":
        pytest.fail("the probe root lost the agent file")
    staged = sorted(p.name for p in (root / "evals/qa").iterdir())
    if staged != list(CASES):
        pytest.fail(f"staged cases {staged}, expected {list(CASES)}")
    if (root / "evals/critic").exists():
        pytest.fail("the probe root staged another agent's cases")


def test_the_probe_root_and_the_agent_root_differ_only_in_the_agent_key(tmp_path: Path) -> None:
    repo = _repo(tmp_path, settings='{"keep": 1}')
    agent_root = run.build_agent_root(repo, tmp_path / "a", "qa")
    probe_root = run.build_agent_root(repo, tmp_path / "p", "qa", select=False)
    if _settings(agent_root) != {"keep": 1, "agent": "qa"}:
        pytest.fail(f"agent root settings {_settings(agent_root)}")
    if _settings(probe_root) != {"keep": 1}:
        pytest.fail(f"probe root settings {_settings(probe_root)}, expected only keep=1")

    def files(root: Path) -> dict[str, bytes]:
        return {
            str(p.relative_to(root)): p.read_bytes()
            for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "settings.json"
        }

    if files(agent_root) != files(probe_root):
        pytest.fail("the probe root and the agent root differ outside settings.json")


def test_the_probe_root_removes_an_agent_key_the_plugin_settings_already_hold(
    tmp_path: Path,
) -> None:
    repo = _repo(tmp_path, settings='{"keep": 1, "agent": "critic"}')
    root = run.build_agent_root(repo, tmp_path / "work", "qa", select=False)
    if _settings(root) != {"keep": 1}:
        pytest.fail(f"settings {_settings(root)}, expected the agent key removed and keep=1 kept")


def test_the_probe_root_keeps_the_agent_name_and_case_checks(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    for agent in ("nope", "../qa"):
        with pytest.raises(ValueError, match="agent"):
            run.build_agent_root(repo, tmp_path / agent.replace("/", "_"), agent, select=False)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "head",
    [("--mechanism-probe",), ("--trust", "--mechanism-probe")],
    ids=["alone", "with-trust"],
)
def test_the_probe_flag_needs_an_agent(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    head: tuple[str, ...],
) -> None:
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("a refused command ran"))
    code = run.main(_argv(tmp_path, *head, dry_run=True))
    if code != run.EXIT_CONFIG or "--mechanism-probe needs --agent" not in capsys.readouterr().err:
        pytest.fail(f"exit {code}, expected a config error that names the flag")


def test_a_prefix_of_the_probe_flag_is_not_read_as_the_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`allow_abbrev=False`: `--mech` goes to the runner, which refuses it, not to the wrapper."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    with pytest.raises(SystemExit) as exc:
        run.main(_argv(tmp_path, "--agent", "qa", "--mech", dry_run=True))
    if exc.value.code != run.EXIT_CONFIG:
        pytest.fail(f"exit {exc.value.code}, expected the runner to refuse the unknown flag")
    if (tmp_path / "work/root").exists():
        pytest.fail("the runner staged a root for an unknown flag")


def test_a_probe_dry_run_stages_no_agent_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    code = run.main(_argv(tmp_path, "--agent", "qa", "--mechanism-probe", dry_run=True))
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected 0")
    if "agent" in _settings(tmp_path / "work/root"):
        pytest.fail("the dry run staged a root that selects the agent")
    if not (tmp_path / "work/root/agents/qa.md").is_file():
        pytest.fail("the dry run staged a root without the agent file")
    if "--keep-temp" not in capsys.readouterr().out:
        pytest.fail("the probe pass does not keep the traces the aggregate reads")
    if (tmp_path / "repo/evals/agents/ledger.jsonl").exists():
        pytest.fail("a dry run wrote a ledger line")


# --------------------------------------------------------------------------- #
# Paid pass, host replaced
# --------------------------------------------------------------------------- #
def _trace(directory: Path, name: str) -> str:
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        {"message": {"role": "assistant", "content": [{"type": "tool_use"}]}},
        {"message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
    ]
    path = directory / f"{name}.jsonl"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return str(path)


def _host_result(out: Path, flags: list[bool], *, traces: bool = True) -> dict:
    """A host result for the qa cases: every case gets one with-arm run per pass flag.

    Returns:
        The host result object.
    """
    cases = []
    for case in CASES:
        runs = []
        for i, flag in enumerate(flags):
            grader = {"name": "rx", "passed": flag, "weight": 1, "scored": True}
            trace = _trace(out / "traces", f"{case}-{i}") if traces else None
            runs.append({"graders": [grader], "score": float(flag), "tracePath": trace})
        cases.append(
            {
                "name": f"qa.{case}",
                "graders": [{"name": "rx", "type": "regex"}],
                "arms": {"with": runs},
            }
        )
    # The identity fields of the recorded host result, which `parse_aggregate` checks.
    head = json.loads(HOST_FIXTURE.read_text(encoding="utf-8"))
    keys = ("schemaVersion", "claudeVersion", "startedAt", "partial")
    return {**{k: head[k] for k in keys}, "cases": cases}


def _paid_probe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    result: dict | None,
    *,
    code: int = 0,
    probe: bool = True,
) -> tuple[int, list[list[str]]]:
    """Run a paid `--mechanism-probe` pass with the host replaced by a stub.

    Returns:
        The wrapper exit code and the host commands.
    """
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: float | bool) -> SimpleNamespace:
        calls.append(list(cmd))
        if result is not None:
            out = Path(cmd[cmd.index("--output-dir") + 1])
            (out / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return SimpleNamespace(returncode=code, stdout="", stderr="")

    runner = _load("skills_run_probe_stub", "evals/skills/run.py")
    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(run=fake_run))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    head = ("--agent", "qa", "--mechanism-probe") if probe else ("--agent", "qa")
    exit_code = run.main(_argv(tmp_path, *head))
    return exit_code, calls


def _ledger(tmp_path: Path) -> list[dict]:
    text = (tmp_path / "repo/evals/agents/ledger.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_a_paid_probe_stores_a_classed_aggregate_under_its_own_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_reads: list[tuple[str | None, bool]]
) -> None:
    out = tmp_path / "work"
    out.mkdir()
    result = _host_result(out, [False, False])
    code, calls = _paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected 0")
    if owner_reads != [("qa", False)]:
        pytest.fail(f"owner-read checks {owner_reads}, expected one agent check for qa")
    if len(calls) != 1 or "--keep-temp" not in calls[0]:
        pytest.fail(f"host commands {calls}, expected one with --keep-temp")
    if "agent" in _settings(out / "root"):
        pytest.fail("the paid probe ran a root that selects the agent")
    entries = _ledger(tmp_path)
    if [e["skill"] for e in entries] != ["agent:qa:probe"]:
        pytest.fail(f"ledger labels {[e['skill'] for e in entries]}, expected agent:qa:probe")
    stored = json.loads((out / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    classes = {r.get("skilloptClass") for c in stored["cases"] for r in c["arms"]["with"]}
    if classes != {"genuine"}:
        pytest.fail(f"stored classes {classes}, expected every run genuine")


def test_a_paid_probe_is_refused_without_an_owner_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    seen: list[tuple[str | None, bool]] = []

    def refused(_repo: Path, agent: str | None, *, trust: bool) -> str:
        seen.append((agent, trust))
        return "bound-path hash differs"

    monkeypatch.setattr(run, "owner_read_refusal", refused)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("a refused pass ran"))
    code = run.main(_argv(tmp_path, "--agent", "qa", "--mechanism-probe"))
    err = capsys.readouterr().err
    if code != run.EXIT_CONFIG or "bound-path hash differs" not in err:
        pytest.fail(f"exit {code}, stderr {err!r}; expected the owner-read refusal")
    if seen != [("qa", False)]:
        pytest.fail(f"owner-read checks {seen}, expected the agent check for qa")


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize("name", ["result.json", "aggregate-result.json"])
def test_a_paid_probe_refuses_an_out_that_holds_an_earlier_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    out = tmp_path / "work"
    out.mkdir()
    (out / name).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("a refused pass ran"))
    if run.main(_argv(tmp_path, "--agent", "qa", "--mechanism-probe")) != run.EXIT_CONFIG:
        pytest.fail(f"an --out holding {name} was not refused")


@pytest.mark.usefixtures("owner_reads")
def test_a_paid_probe_with_no_result_exits_3_and_writes_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, _calls = _paid_probe(tmp_path, monkeypatch, None)
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3")
    if (tmp_path / "work" / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("an aggregate was written without a host result")
    if _ledger(tmp_path)[0]["skill"] != "agent:qa:probe":
        pytest.fail("the ledger line of a failed probe has the wrong label")


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize("partial", [True, None], ids=["partial", "does-not-say"])
def test_a_partial_probe_result_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, partial: bool | None
) -> None:
    """A partial probe would score only the cases it ran, so it must not reach `trust probe`."""
    out = tmp_path / "work"
    out.mkdir()
    result = _host_result(out, [False, False])
    if partial is None:
        del result["partial"]
    else:
        result["partial"] = partial
    code, _calls = _paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3 for a partial probe result")
    if (out / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("a partial probe result was stored as an aggregate")


@pytest.mark.usefixtures("owner_reads")
def test_a_probe_that_ran_fewer_cases_gets_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An `--only` prune says `partial: false` but scores fewer cases, so it is refused too."""
    out = tmp_path / "work"
    out.mkdir()
    result = _host_result(out, [False, False])
    result["cases"] = result["cases"][:1]
    code, _calls = _paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_EXTERNAL or (out / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail(f"exit {code}; a one-case probe of a three-case agent must store nothing")
    if "holds 1 distinct case(s), not the 3 of qa" not in capsys.readouterr().err:
        pytest.fail("the refusal does not name the case count")


def test_the_probe_aggregate_is_written_from_the_object_the_check_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The file is read once: a result that turns partial after the check cannot be stored."""
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    first = _host_result(tmp_path, [False, False])
    reads: list[Path] = []

    def changing(path: Path) -> dict:
        reads.append(path)
        return first if len(reads) == 1 else {**first, "partial": True}

    code = run.store_agent_aggregate(tmp_path / "result.json", [], 0, changing, probe_agent="qa")
    if code != run.EXIT_OK or len(reads) != 1:
        pytest.fail(f"exit {code} after {len(reads)} read(s); expected one read and exit 0")
    stored = json.loads((tmp_path / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    if stored.get("partial") is not False:
        pytest.fail(
            f"the stored aggregate is not the checked object: partial={stored.get('partial')}"
        )


@pytest.mark.usefixtures("owner_reads")
def test_a_partial_agent_pass_still_stores_its_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The partial refusal is probe-only: the evidence gate refuses a partial agent aggregate."""
    out = tmp_path / "work"
    out.mkdir()
    result = {**_host_result(out, [True, True]), "partial": True}
    code, _calls = _paid_probe(tmp_path, monkeypatch, result, probe=False)
    if code != run.EXIT_OK or not (out / run.aggregate.AGGREGATE_FILE).is_file():
        pytest.fail(f"exit {code}; a partial --agent pass must keep its aggregate and host code")


@pytest.mark.usefixtures("owner_reads")
def test_a_probe_host_timeout_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "REPO", _repo(tmp_path))
    runner = _load("skills_run_probe_timeout", "evals/skills/run.py")
    real = runner.subprocess

    def fake_run(cmd: list[str], **kwargs: float) -> SimpleNamespace:
        raise real.TimeoutExpired(cmd, float(kwargs["timeout"]), output=b"")

    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(**{**vars(real), "run": fake_run}))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    code = run.main(_argv(tmp_path, "--agent", "qa", "--mechanism-probe"))
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3")
    if (tmp_path / "work" / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("a timed out probe wrote an aggregate")


# --------------------------------------------------------------------------- #
# The aggregate is the input `trust probe --agent` scores
# --------------------------------------------------------------------------- #
def _baseline(directory: Path) -> Path:
    """Store a baseline aggregate the same way an `--agent` pass does.

    Returns:
        The stored aggregate path.
    """
    directory.mkdir(parents=True)
    host = _host_result(directory, [True, True])
    (directory / "result.json").write_text(json.dumps(host), encoding="utf-8")
    reader = _load("skills_run_probe_reader", "evals/skills/run.py").read_result
    if run.aggregate.write_agent_aggregate(directory, read_result=reader) != run.EXIT_OK:
        pytest.fail(f"baseline aggregate in {directory} was not written")
    return directory / run.aggregate.AGGREGATE_FILE


def _trust_probe(
    tmp_path: Path, files: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> tuple[int, dict]:
    """Run `skillopt trust probe --agent --case-prefix qa` on the stored files, as the README says.

    Returns:
        The command exit code and the report it prints.
    """
    manifest = tmp_path / "manifest.json"
    gated = {"gated": True}
    tasks = {"verdict-S1": gated, "verdict-S2": gated, "verdict-S3": gated}
    if tuple(tasks) != CASES:
        pytest.fail(f"manifest tasks {tuple(tasks)} differ from the staged cases {CASES}")
    manifest.write_text(json.dumps({"tasks": tasks}), "utf-8")
    a, b, probe = (str(f) for f in files)
    argv = ["trust", "probe", "--agent", "--case-prefix", "qa", "--manifest", str(manifest)]
    argv += ["--sample-a", a, "--sample-b", b, "--probe", probe]
    capsys.readouterr()
    code = run.aggregate.skillopt_module("skillopt").main(argv)
    printed = capsys.readouterr()
    try:
        return code, json.loads(printed.out)
    except json.JSONDecodeError:
        pytest.fail(f"trust probe printed no report: {printed.out!r} {printed.err!r}")


@pytest.mark.usefixtures("owner_reads")
@pytest.mark.parametrize(
    ("probe", "expected"),
    [
        (([False, False], True), (True, False)),
        (([True, True], True), (False, False)),
        (([False, False], False), (False, True)),
    ],
    ids=["agent-key-matters", "agent-key-no-effect", "unknown-runs-refuse"],
)
def test_mechanism_probe_scores_the_stored_probe_aggregate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    probe: tuple[list[bool], bool],
    expected: tuple[bool, bool],
) -> None:
    """The report the receipt stores as `trust.probe` comes from the skillopt CLI.

    *probe* is the pass flags of each probe run and whether the runs have traces.
    """
    out = tmp_path / "work"
    out.mkdir()
    result = _host_result(out, probe[0], traces=probe[1])
    code, _calls = _paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_OK:
        pytest.fail(f"probe pass exit {code}, expected 0")
    files = (_baseline(tmp_path / "base-a"), _baseline(tmp_path / "base-b"))
    code, report = _trust_probe(tmp_path, (*files, out / run.aggregate.AGGREGATE_FILE), capsys)
    if (report["passed"], report["refused"]) != expected:
        pytest.fail(f"report {report}, expected (passed, refused) {expected}")
    if code != (0 if expected[0] else 1):
        pytest.fail(f"trust probe exit {code} disagrees with passed={expected[0]}")
