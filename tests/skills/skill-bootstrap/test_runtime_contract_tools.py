"""Run the capability-script command lines SKILL.md documents, under the host contract.

Companion to test_runtime_contract.py, which runs the `bootstrap_boundary.py` lines.
This file runs the mine, forms, drift, eval, and ADR backfill commands.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from adr_helpers import commit, git, new_repo, run_cli
from bootstrap_helpers import write

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_runtime_contract import (
    LINE_RE,
    PLUGIN_ROOT,
    REPO_ROOT,
    SKILL_MD,
    SKILL_NAME,
    _bash,
    _host_env,
)

if TYPE_CHECKING:
    from adr_helpers import AdrCliPayload

CAPABILITY_LINE_RE = re.compile(r"bootstrap_(mine|forms|drift|eval)\.py (\w+)")
ADR_DIR = ".project-toolkit/architecture"
EXISTING_ADR = f"{ADR_DIR}/ADR-122-storage.md"
DRAFT_ADR = f"{ADR_DIR}/ADR-123-store-events-in-sqlite.md"
ADR_COMMAND_RE = re.compile(r'python3((?: -[A-Za-z]+)*) "\$SKILL_ROOT/scripts/([^"\n]+)" (\w+)')
LOCAL_ADR_SKILL = Path(".claude/skills/skill-bootstrap")


def _capability_commands(files: dict[str, Path]) -> list[tuple[str, str]]:
    """Return every documented non-boundary command, placeholders filled, in order."""
    commands: list[tuple[str, str]] = []
    for line in LINE_RE.findall(SKILL_MD.read_text(encoding="utf-8")):
        match = CAPABILITY_LINE_RE.search(line)
        if match is None:
            continue
        text = line
        for placeholder, value in (
            ("<new-skill>", SKILL_NAME),
            ("<output-root>", ".claude/skills"),
            ("<generated-prefix>", "src/"),
            ("<plan path>", str(files["plan"])),
            ("<cases path>", str(files["cases"])),
            ("<frozen path>", str(files["frozen"])),
            ("<results path>", str(files["results"])),
        ):
            text = text.replace(placeholder, value)
        assert "<" not in text, f"unfilled placeholder: {text}"
        commands.append((f"{match.group(1)} {match.group(2)}", text))
    return commands


def _seed_capability_run(repo: Path, scratch: Path) -> dict[str, Path]:
    """Write a consumer skill and the out-of-repo run files the documented lines read."""
    scratch.mkdir(parents=True, exist_ok=True)
    write(repo, f".claude/skills/{SKILL_NAME}/SKILL.md", "Run `README.md` first.\n")
    write(repo, f".claude/skills/{SKILL_NAME}/scripts/gates.py", "print('ok')\n")
    write(
        repo,
        f".claude/skills/{SKILL_NAME}/reverify.json",
        json.dumps({"checks": [{"id": "R1", "kind": "path_exists", "path": "README.md"}]}),
    )
    files = {name: scratch / f"{name}.json" for name in ("plan", "cases", "frozen")}
    files["results"] = scratch / "results.jsonl"
    files["plan"].write_text(
        json.dumps(
            {
                "project": "demo",
                "mode": "workflow",
                "items": [
                    {
                        "id": "I1",
                        "skill": SKILL_NAME,
                        "lens": "change-control",
                        "claim": "Each path maps to its gates",
                        "evidence": ["commit abc1234"],
                        "computable": True,
                        "form": "instrument",
                        "script": "scripts/gates.py",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    files["cases"].write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "C1",
                        "skill": SKILL_NAME,
                        "source": "outcome:demo",
                        "prompt": "Which gates run?",
                        "grader": {"kind": "contains_all", "terms": ["lint"]},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    files["results"].write_text(
        "\n".join(
            json.dumps({"case_id": "C1", "condition": condition, "output": output})
            for condition, output in (("baseline", "none"), ("with_skill", "lint runs"))
        )
        + "\n",
        encoding="utf-8",
    )
    return files


def test_skill_md_documents_every_capability_subcommand(tmp_path: Path) -> None:
    files = {name: tmp_path / name for name in ("plan", "cases", "frozen", "results")}

    documented = {name for name, _ in _capability_commands(files)}

    assert documented == {
        "mine candidates",
        "mine claims",
        "forms check",
        "eval freeze",
        "eval score",
        "drift check",
    }


def test_documented_capability_commands_run_from_a_consumer_repo(
    repo: Path, tmp_path: Path
) -> None:
    files = _seed_capability_run(repo, tmp_path / "scratch")
    env = _host_env(PLUGIN_ROOT)

    results = [(name, _bash(command, repo, env)) for name, command in _capability_commands(files)]

    failed = [(name, r.returncode, r.stdout + r.stderr) for name, r in results if r.returncode]
    assert (failed, files["frozen"].is_file()) == ([], True)


def test_documented_capability_commands_fail_without_a_plugin_root(
    repo: Path, tmp_path: Path
) -> None:
    files = _seed_capability_run(repo, tmp_path / "scratch")
    shutil.rmtree(repo / ".claude" / "skills" / "skill-bootstrap", ignore_errors=True)

    results = [_bash(command, repo, _host_env(None)) for _, command in _capability_commands(files)]

    assert all(r.returncode != 0 for r in results)


@pytest.fixture(params=["claude", "codex", "copilot-cli", "cursor", "hermes", "muse"])
def adr_scripts(request: pytest.FixtureRequest) -> Path:
    pack = "hermes/project-toolkit-authoring" if request.param == "hermes" else request.param
    return REPO_ROOT / "src" / pack / "skills" / "skill-bootstrap" / "scripts"


def _backfill_command(scripts: Path, repo: Path, cli: str, *args: str) -> AdrCliPayload:
    reference = (scripts.parent / "references" / "adr-backfill.md").read_text(encoding="utf-8")
    commands = {
        (name, command): tuple(flags.split())
        for flags, name, command in ADR_COMMAND_RE.findall(reference)
    }
    code, payload = run_cli(
        *args, cwd=repo, script=scripts / cli, python_flags=commands[cli, args[0]]
    )
    if code:
        pytest.fail(f"{cli} {args[0]} exited {code}: {payload}")
    return payload


def _seed_adr_backfill(tmp_path: Path, adr_scripts: Path) -> tuple[Path, str, str]:
    repo = new_repo(tmp_path / "consumer repo")
    git(repo, "remote", "add", "origin", "https://github.com/example/consumer.git")
    write(repo, EXISTING_ADR, "# ADR-122: Storage\n\n## Status\n\nAccepted\n")
    commit(repo, "docs: record the storage ADR")
    approved = commit(
        repo,
        "feat(storage)!: Store events in SQLite\n\n"
        "We chose SQLite because replay must run offline.",
    )
    declined = commit(repo, "feat(api)!: Replace the v1 endpoint")
    shutil.copytree(
        adr_scripts.parent, repo / LOCAL_ADR_SKILL, ignore=shutil.ignore_patterns("__pycache__")
    )
    return repo, approved, declined


def test_scan_then_draft_only_the_approved_decision(adr_scripts: Path, tmp_path: Path) -> None:
    repo, approved, declined = _seed_adr_backfill(tmp_path, adr_scripts)
    adr_scripts = repo / LOCAL_ADR_SKILL / "scripts"
    original = (repo / EXISTING_ADR).read_bytes()
    snapshot = str(tmp_path / "snapshot.json")
    report = str(tmp_path / "scan.json")
    scope = ("--repo", ".", "--output-root", ".claude/skills")
    _backfill_command(
        adr_scripts, repo, "bootstrap_boundary.py", "snapshot", *scope, "--out", snapshot
    )

    located = _backfill_command(adr_scripts, repo, "bootstrap_adr.py", "locate", "--repo", ".")
    scan = _backfill_command(
        adr_scripts, repo, "bootstrap_adr.py", "scan", "--repo", ".", "--out", report
    )
    verify = ("verify", *scope, "--snapshot", snapshot)
    observed = {
        "folder": located["primary"],
        "next_number": located["next_number"],
        "proposals": sorted(candidate["id"] for candidate in scan["candidates"]),
        "proposal_writes": _backfill_command(adr_scripts, repo, "bootstrap_boundary.py", *verify)[
            "changed"
        ],
    }

    _backfill_command(
        adr_scripts,
        repo,
        "bootstrap_adr.py",
        "draft",
        "--scan",
        report,
        "--id",
        f"c-{approved[:7]}",
        "--out",
        ADR_DIR,
        "--status",
        "Proposed",
    )
    text = (repo / DRAFT_ADR).read_text(encoding="utf-8")
    verified = _backfill_command(
        adr_scripts, repo, "bootstrap_boundary.py", *verify, "--also-create", DRAFT_ADR
    )
    rescan = _backfill_command(
        adr_scripts,
        repo,
        "bootstrap_adr.py",
        "scan",
        "--repo",
        ".",
        "--out",
        str(tmp_path / "rescan.json"),
    )
    observed.update(
        title=text.splitlines()[0],
        status=text.partition("## Status\n\n")[2].split("\n", 1)[0],
        source_quoted="> We chose SQLite because replay must run offline." in text,
        source_linked=f"https://github.com/example/consumer/commit/{approved}" in text,
        original_adr=(repo / EXISTING_ADR).read_bytes(),
        draft_writes=verified["changed"],
        violations=verified["violations"],
        remaining=[candidate["id"] for candidate in rescan["candidates"]],
        bytecode=[path.name for path in adr_scripts.rglob("__pycache__")],
    )
    assert observed == {
        "folder": ADR_DIR,
        "next_number": 123,
        "proposals": sorted([f"c-{approved[:7]}", f"c-{declined[:7]}"]),
        "proposal_writes": [],
        "title": "# ADR-123: Store events in SQLite",
        "status": "Proposed",
        "source_quoted": True,
        "source_linked": True,
        "original_adr": original,
        "draft_writes": [DRAFT_ADR],
        "violations": [],
        "remaining": [f"c-{declined[:7]}"],
        "bytecode": [],
    }
