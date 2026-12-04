"""`evals/agents/run.py --mechanism-probe` stages and runs the agent probe root.

ADR-057 Amendment 2026-12-01 item 5: the probe root is the staged agent root with the agent file
kept and the `agent` key removed from `settings.json`. The pass stores the same classed aggregate
as an `--agent` pass. `test_agent_cases_probe_guard.py` covers which results become an aggregate.
No test calls the host.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from pathlib import Path

from tests.agent_probe_support import (
    CASES,
    argv,
    host_result,
    ledger,
    load,
    make_repo,
    paid_probe,
    record_owner_reads,
    run,
    settings,
)


@pytest.fixture
def owner_reads(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str | None, bool]]:
    """Give the owner read and record each check.

    Returns:
        The recorded `(agent, trust)` calls.
    """
    return record_owner_reads(monkeypatch)


# --------------------------------------------------------------------------- #
# Staging
# --------------------------------------------------------------------------- #
def test_the_probe_root_drops_the_agent_key_and_keeps_the_agent_file_and_cases(
    tmp_path: Path,
) -> None:
    root = run.build_agent_root(make_repo(tmp_path), tmp_path / "work", "qa", select=False)
    if "agent" in settings(root):
        pytest.fail(f"probe root settings {settings(root)} still select an agent")
    if (root / "agents/qa.md").read_text(encoding="utf-8") != "qa agent":
        pytest.fail("the probe root lost the agent file")
    staged = sorted(p.name for p in (root / "evals/qa").iterdir())
    if staged != list(CASES):
        pytest.fail(f"staged cases {staged}, expected {list(CASES)}")
    if (root / "evals/critic").exists():
        pytest.fail("the probe root staged another agent's cases")


def test_the_probe_root_and_the_agent_root_differ_only_in_the_agent_key(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, settings='{"keep": 1}')
    agent_root = run.build_agent_root(repo, tmp_path / "a", "qa")
    probe_root = run.build_agent_root(repo, tmp_path / "p", "qa", select=False)
    if settings(agent_root) != {"keep": 1, "agent": "qa"}:
        pytest.fail(f"agent root settings {settings(agent_root)}")
    if settings(probe_root) != {"keep": 1}:
        pytest.fail(f"probe root settings {settings(probe_root)}, expected only keep=1")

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
    repo = make_repo(tmp_path, settings='{"keep": 1, "agent": "critic"}')
    root = run.build_agent_root(repo, tmp_path / "work", "qa", select=False)
    if settings(root) != {"keep": 1}:
        pytest.fail(f"settings {settings(root)}, expected the agent key removed and keep=1 kept")


def test_the_probe_root_keeps_the_agent_name_and_case_checks(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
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
    code = run.main(argv(tmp_path, *head, dry_run=True))
    if code != run.EXIT_CONFIG or "--mechanism-probe needs --agent" not in capsys.readouterr().err:
        pytest.fail(f"exit {code}, expected a config error that names the flag")


def test_a_prefix_of_the_probe_flag_is_not_read_as_the_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`allow_abbrev=False`: `--mech` goes to the runner, which refuses it, not to the wrapper."""
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    with pytest.raises(SystemExit) as exc:
        run.main(argv(tmp_path, "--agent", "qa", "--mech", dry_run=True))
    if exc.value.code != run.EXIT_CONFIG:
        pytest.fail(f"exit {exc.value.code}, expected the runner to refuse the unknown flag")
    if (tmp_path / "work/root").exists():
        pytest.fail("the runner staged a root for an unknown flag")


def test_a_probe_dry_run_stages_no_agent_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    code = run.main(argv(tmp_path, "--agent", "qa", "--mechanism-probe", dry_run=True))
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected 0")
    if "agent" in settings(tmp_path / "work/root"):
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
def test_a_paid_probe_stores_a_classed_aggregate_under_its_own_label(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owner_reads: list[tuple[str | None, bool]]
) -> None:
    out = tmp_path / "work"
    out.mkdir()
    result = host_result(out, [False, False])
    code, calls = paid_probe(tmp_path, monkeypatch, result)
    if code != run.EXIT_OK:
        pytest.fail(f"exit {code}, expected 0")
    if owner_reads != [("qa", False)]:
        pytest.fail(f"owner-read checks {owner_reads}, expected one agent check for qa")
    if len(calls) != 1 or "--keep-temp" not in calls[0]:
        pytest.fail(f"host commands {calls}, expected one with --keep-temp")
    if "agent" in settings(out / "root"):
        pytest.fail("the paid probe ran a root that selects the agent")
    entries = ledger(tmp_path)
    if [e["skill"] for e in entries] != ["agent:qa:probe"]:
        pytest.fail(f"ledger labels {[e['skill'] for e in entries]}, expected agent:qa:probe")
    stored = json.loads((out / run.aggregate.AGGREGATE_FILE).read_text(encoding="utf-8"))
    classes = {r.get("skilloptClass") for c in stored["cases"] for r in c["arms"]["with"]}
    if classes != {"genuine"}:
        pytest.fail(f"stored classes {classes}, expected every run genuine")


def test_a_paid_probe_is_refused_without_an_owner_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    seen: list[tuple[str | None, bool]] = []

    def refused(_root: Path, agent: str | None, *, trust: bool) -> str:
        seen.append((agent, trust))
        return "bound-path hash differs"

    monkeypatch.setattr(run, "owner_read_refusal", refused)
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("a refused pass ran"))
    code = run.main(argv(tmp_path, "--agent", "qa", "--mechanism-probe"))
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
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    out = tmp_path / "work"
    out.mkdir()
    (out / name).write_text("{}", encoding="utf-8")
    monkeypatch.setattr(run, "_skills_run", lambda: pytest.fail("a refused pass ran"))
    if run.main(argv(tmp_path, "--agent", "qa", "--mechanism-probe")) != run.EXIT_CONFIG:
        pytest.fail(f"an --out holding {name} was not refused")


@pytest.mark.usefixtures("owner_reads")
def test_a_paid_probe_with_no_result_exits_3_and_writes_no_aggregate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, _calls = paid_probe(tmp_path, monkeypatch, None)
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3")
    if (tmp_path / "work" / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("an aggregate was written without a host result")
    if ledger(tmp_path)[0]["skill"] != "agent:qa:probe":
        pytest.fail("the ledger line of a failed probe has the wrong label")


@pytest.mark.usefixtures("owner_reads")
def test_a_probe_host_timeout_exits_3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(run, "REPO", make_repo(tmp_path))
    runner = load("skills_run_probe_timeout", "evals/skills/run.py")
    real = runner.subprocess

    def fake_run(cmd: list[str], **kwargs: float) -> SimpleNamespace:
        raise real.TimeoutExpired(cmd, float(kwargs["timeout"]), output=b"")

    monkeypatch.setattr(runner, "subprocess", SimpleNamespace(**{**vars(real), "run": fake_run}))
    monkeypatch.setattr(run, "_skills_run", lambda: runner)
    code = run.main(argv(tmp_path, "--agent", "qa", "--mechanism-probe"))
    if code != run.EXIT_EXTERNAL:
        pytest.fail(f"exit {code}, expected 3")
    if (tmp_path / "work" / run.aggregate.AGGREGATE_FILE).exists():
        pytest.fail("a timed out probe wrote an aggregate")
